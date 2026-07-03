import json
from datetime import date
from dateutil.relativedelta import relativedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.permissions import Role
from app.core.security import hash_password
from app.repositories.banking_repository import BankingRepository
from app.schemas.auth import AuthenticatedUser
from app.schemas.banking import CondicionRequest, ObservacionRequest, ProductoFinancieroUpdate, RechazoRequest, UsuarioCreate, UsuarioUpdate
from app.schemas.credito import SimulacionCreditoRequest
from app.services.credito_service import simular_credito


class AdminService:
    def __init__(self, db: Session, clientes_db: Session | None = None):
        self.db = db
        self.repo = BankingRepository(db)
        self.clientes_db = clientes_db or db
        self.clientes_repo = BankingRepository(self.clientes_db)

    def dashboard(self) -> dict:
        data = self.repo.one(
            """
            select
              count(*) filter (where estado in ('ENVIADO','RECIBIDO_COMITE','EN_EVALUACION')) as pendientes,
              count(*) filter (where estado = 'APROBADO') as aprobadas,
              count(*) filter (where estado = 'RECHAZADO') as rechazadas,
              count(*) filter (where estado = 'DESEMBOLSADO') as desembolsadas,
              coalesce(sum(monto) filter (where estado = 'DESEMBOLSADO'), 0) as monto_desembolsado
            from solicitudes_credito
            """
        )
        return {"success": True, "data": data}

    def solicitudes(self) -> dict:
        data = self.repo.many(
            """
            select s.*, uc.nombre as cliente_nombre, c.documento, ua.nombre as asesor_nombre
            from solicitudes_credito s
            join clientes c on c.id = s.cliente_id
            join usuarios uc on uc.id = c.usuario_id
            left join asesores a on a.id = s.asesor_id
            left join usuarios ua on ua.id = a.usuario_id
            order by s.created_at desc
            """
        )
        return {"success": True, "data": data}

    def solicitud_detalle(self, solicitud_id: str) -> dict:
        solicitud = self.repo.one("select * from solicitudes_credito where id = :id", {"id": solicitud_id})
        if solicitud is None:
            raise HTTPException(status_code=404, detail="Solicitud no encontrada")
        return {"success": True, "data": solicitud}

    def observar(self, solicitud_id: str, payload: ObservacionRequest, user: AuthenticatedUser) -> dict:
        solicitud = self.solicitud_detalle(solicitud_id)["data"]
        if solicitud["estado"] in {"RECHAZADO", "DESEMBOLSADO"}:
            raise HTTPException(status_code=400, detail="No se puede observar una solicitud cerrada")
        data = self.repo.one(
            """
            update solicitudes_credito
            set estado = 'EN_EVALUACION',
                condicion = :motivo,
                updated_at = now()
            where id = :id
            returning *
            """,
            {"id": solicitud_id, "motivo": payload.motivo},
        )
        self.repo.execute(
            """
            insert into comite_decisiones (solicitud_id, usuario_id, decision, motivo)
            values (:solicitud_id, :usuario_id, 'OBSERVADO', :motivo)
            """,
            {"solicitud_id": solicitud_id, "usuario_id": user.user_id, "motivo": payload.motivo},
        )
        self.repo.create_sync_outbox("SOLICITUD_OBSERVADA", "solicitudes_credito", solicitud_id, {"observado_por": user.user_id, "motivo": payload.motivo})
        self.repo.create_notification(data["cliente_id"], "Solicitud observada", payload.motivo)
        self._actualizar_solicitud_cliente(data)
        self.db.commit()
        if self.clientes_db is not self.db:
            self.clientes_db.commit()
        return {"success": True, "data": data}

    def aprobar(self, solicitud_id: str, user: AuthenticatedUser) -> dict:
        solicitud = self.solicitud_detalle(solicitud_id)["data"]
        if solicitud["estado"] not in {"ENVIADO", "RECIBIDO_COMITE", "EN_EVALUACION", "CONDICIONADO"}:
            raise HTTPException(status_code=400, detail="La solicitud no esta en estado aprobable")
        self._validar_evaluacion_para_aprobar(solicitud_id)
        data = self.repo.one(
            """
            update solicitudes_credito
            set estado = 'APROBADO',
                decision_comite = 'APROBADO',
                monto_aprobado = coalesce(monto_aprobado, monto),
                updated_at = now()
            where id = :id
            returning *
            """,
            {"id": solicitud_id},
        )
        self.repo.execute(
            """
            insert into comite_decisiones (solicitud_id, usuario_id, decision, monto_aprobado)
            values (:solicitud_id, :usuario_id, 'APROBADO', :monto_aprobado)
            """,
            {"solicitud_id": solicitud_id, "usuario_id": user.user_id, "monto_aprobado": data["monto_aprobado"]},
        )
        self.repo.create_sync_outbox("SOLICITUD_APROBADA", "solicitudes_credito", solicitud_id, {"aprobado_por": user.user_id})
        self.repo.create_notification(data["cliente_id"], "Credito aprobado", f"Tu expediente {data['expediente']} fue aprobado.")
        self._actualizar_solicitud_cliente(data)
        self.db.commit()
        if self.clientes_db is not self.db:
            self.clientes_db.commit()
        return {"success": True, "data": data}

    def rechazar(self, solicitud_id: str, payload: RechazoRequest, user: AuthenticatedUser) -> dict:
        self.solicitud_detalle(solicitud_id)
        data = self.repo.one(
            """
            update solicitudes_credito
            set estado = 'RECHAZADO',
                decision_comite = 'RECHAZADO',
                motivo_rechazo = :motivo,
                monto_aprobado = null,
                updated_at = now()
            where id = :id
            returning *
            """,
            {"id": solicitud_id, "motivo": payload.motivo},
        )
        self.repo.execute(
            """
            insert into comite_decisiones (solicitud_id, usuario_id, decision, motivo)
            values (:solicitud_id, :usuario_id, 'RECHAZADO', :motivo)
            """,
            {"solicitud_id": solicitud_id, "usuario_id": user.user_id, "motivo": payload.motivo},
        )
        self.repo.create_sync_outbox("SOLICITUD_RECHAZADA", "solicitudes_credito", solicitud_id, {"rechazado_por": user.user_id, "motivo": payload.motivo})
        self.repo.create_notification(data["cliente_id"], "Solicitud rechazada", payload.motivo)
        self._actualizar_solicitud_cliente(data)
        self.db.commit()
        if self.clientes_db is not self.db:
            self.clientes_db.commit()
        return {"success": True, "data": data}

    def condicionar(self, solicitud_id: str, payload: CondicionRequest, user: AuthenticatedUser) -> dict:
        solicitud = self.solicitud_detalle(solicitud_id)["data"]
        if payload.monto_aprobado > solicitud["monto"]:
            raise HTTPException(status_code=400, detail="El monto aprobado no puede superar al monto solicitado")
        self._validar_evaluacion_para_aprobar(solicitud_id, permite_observado=True)
        data = self.repo.one(
            """
            update solicitudes_credito
            set estado = 'CONDICIONADO',
                decision_comite = 'CONDICIONADO',
                condicion = :condicion,
                monto_aprobado = :monto_aprobado,
                updated_at = now()
            where id = :id
            returning *
            """,
            {"id": solicitud_id, "condicion": payload.condicion, "monto_aprobado": payload.monto_aprobado},
        )
        self.repo.execute(
            """
            insert into comite_decisiones (solicitud_id, usuario_id, decision, motivo, monto_aprobado)
            values (:solicitud_id, :usuario_id, 'CONDICIONADO', :motivo, :monto_aprobado)
            """,
            {
                "solicitud_id": solicitud_id,
                "usuario_id": user.user_id,
                "motivo": payload.condicion,
                "monto_aprobado": payload.monto_aprobado,
            },
        )
        self.repo.create_sync_outbox("SOLICITUD_CONDICIONADA", "solicitudes_credito", solicitud_id, {"condicionado_por": user.user_id})
        self._actualizar_solicitud_cliente(data)
        self.db.commit()
        if self.clientes_db is not self.db:
            self.clientes_db.commit()
        return {"success": True, "data": data}

    def _ensure_productos_financieros_schema(self) -> None:
        self.repo.execute("alter table productos_credito add column if not exists updated_at timestamptz")
        self.repo.execute(
            """
            create table if not exists producto_financiero_config (
              codigo varchar(40) primary key,
              nombre varchar(160) not null,
              tcea_min_referencial numeric(10,6),
              tea_referencial numeric(10,6),
              seguro_desgravamen numeric(10,6) not null default 0,
              itf numeric(10,6) not null default 0,
              gastos_operativos numeric(14,2) not null default 0,
              monto_min numeric(14,2) not null default 0,
              monto_max numeric(14,2) not null default 0,
              plazo_min_meses int not null default 1,
              plazo_max_meses int not null default 60,
              advertencia text not null,
              fuente varchar(240),
              activo boolean not null default true,
              created_at timestamptz not null default now(),
              updated_at timestamptz not null default now()
            );
            create table if not exists auditoria_financiera (
              id uuid primary key default gen_random_uuid(),
              usuario_id uuid references usuarios(id),
              accion varchar(80) not null,
              entidad varchar(80) not null,
              entidad_id varchar(80) not null,
              motivo text not null,
              cambios_json jsonb not null,
              created_at timestamptz not null default now()
            )
            """
        )
        self.repo.execute(
            """
            insert into productos_credito (
              codigo, nombre, tea_min, tea_max, monto_min, monto_max, plazo_min_meses, plazo_max_meses, activo
            ) values (
              'PRESTAMO_PERSONAL', 'Prestamo Personal BanBif', 0.000001, 1.000000, 1000, 80000, 6, 60, true
            )
            on conflict (codigo) do update set
              nombre = excluded.nombre,
              activo = true,
              updated_at = now()
            """
        )
        self.repo.execute(
            """
            insert into producto_financiero_config (
              codigo, nombre, tcea_min_referencial, tea_referencial, seguro_desgravamen, itf,
              gastos_operativos, monto_min, monto_max, plazo_min_meses, plazo_max_meses,
              advertencia, fuente
            ) values (
              'PRESTAMO_PERSONAL',
              'Prestamo Personal BanBif',
              0.213600,
              null,
              0,
              0,
              0,
              1000,
              80000,
              6,
              60,
              'La simulación es referencial. La tasa final, cuota y condiciones están sujetas a evaluación crediticia, perfil del cliente, monto solicitado, plazo elegido y políticas vigentes del banco.',
              'BanBif Prestamos Personales - TCEA desde 21.36% anual referencial'
            )
            on conflict (codigo) do nothing
            """
        )

    def productos_financieros(self) -> dict:
        self._ensure_productos_financieros_schema()
        data = self.repo.many(
            """
            select pc.codigo, pc.nombre, pc.tea_min, pc.tea_max, pc.monto_min, pc.monto_max,
                   pc.plazo_min_meses, pc.plazo_max_meses, pc.activo,
                   cfg.tcea_min_referencial, cfg.tea_referencial, cfg.seguro_desgravamen,
                   cfg.itf, cfg.gastos_operativos, cfg.advertencia, cfg.fuente,
                   cfg.updated_at as config_updated_at
            from productos_credito pc
            left join producto_financiero_config cfg on cfg.codigo = pc.codigo
            order by pc.codigo
            """
        )
        self.db.commit()
        return {"success": True, "data": data}

    def actualizar_producto_financiero(self, codigo: str, payload: ProductoFinancieroUpdate, user: AuthenticatedUser) -> dict:
        self._ensure_productos_financieros_schema()
        current = self.repo.one("select * from producto_financiero_config where codigo = :codigo", {"codigo": codigo})
        if current is None:
            raise HTTPException(status_code=404, detail="Producto financiero no encontrado")
        if payload.monto_min is not None and payload.monto_max is not None and payload.monto_min > payload.monto_max:
            raise HTTPException(status_code=400, detail="El monto minimo no puede ser mayor al monto maximo")
        if payload.plazo_min_meses is not None and payload.plazo_max_meses is not None and payload.plazo_min_meses > payload.plazo_max_meses:
            raise HTTPException(status_code=400, detail="El plazo minimo no puede ser mayor al plazo maximo")

        values = payload.model_dump(exclude_unset=True)
        motivo = values.pop("motivo")
        updated = {
            "nombre": values.get("nombre", current["nombre"]),
            "tcea_min_referencial": values.get("tcea_min_referencial", current["tcea_min_referencial"]),
            "tea_referencial": values.get("tea_referencial", current["tea_referencial"]),
            "seguro_desgravamen": values.get("seguro_desgravamen", current["seguro_desgravamen"]),
            "itf": values.get("itf", current["itf"]),
            "gastos_operativos": values.get("gastos_operativos", current["gastos_operativos"]),
            "monto_min": values.get("monto_min", current["monto_min"]),
            "monto_max": values.get("monto_max", current["monto_max"]),
            "plazo_min_meses": values.get("plazo_min_meses", current["plazo_min_meses"]),
            "plazo_max_meses": values.get("plazo_max_meses", current["plazo_max_meses"]),
            "activo": values.get("activo", current["activo"]),
        }
        data = self.repo.one(
            """
            update producto_financiero_config
            set nombre = :nombre,
                tcea_min_referencial = :tcea_min_referencial,
                tea_referencial = :tea_referencial,
                seguro_desgravamen = :seguro_desgravamen,
                itf = :itf,
                gastos_operativos = :gastos_operativos,
                monto_min = :monto_min,
                monto_max = :monto_max,
                plazo_min_meses = :plazo_min_meses,
                plazo_max_meses = :plazo_max_meses,
                activo = :activo,
                updated_at = now()
            where codigo = :codigo
            returning *
            """,
            {"codigo": codigo, **updated},
        )
        self.repo.execute(
            """
            update productos_credito
            set nombre = :nombre,
                tea_min = coalesce(:tea_referencial, :tcea_min_referencial, tea_min),
                tea_max = greatest(coalesce(:tea_referencial, :tcea_min_referencial, tea_max), tea_min),
                monto_min = :monto_min,
                monto_max = :monto_max,
                plazo_min_meses = :plazo_min_meses,
                plazo_max_meses = :plazo_max_meses,
                activo = :activo,
                updated_at = now()
            where codigo = :codigo
            """,
            {"codigo": codigo, **updated},
        )
        self.repo.execute(
            """
            insert into auditoria_financiera (usuario_id, accion, entidad, entidad_id, motivo, cambios_json)
            values (:usuario_id, 'ACTUALIZAR_PARAMETROS_FINANCIEROS', 'producto_financiero_config', :codigo, :motivo, cast(:cambios as jsonb))
            """,
            {
                "usuario_id": user.user_id,
                "codigo": codigo,
                "motivo": motivo,
                "cambios": json.dumps(values, default=str),
            },
        )
        self.db.commit()
        return {"success": True, "data": data}

    def _validar_evaluacion_para_aprobar(self, solicitud_id: str, permite_observado: bool = False) -> None:
        evaluacion = self.repo.one(
            "select resultado from evaluaciones_credito where solicitud_id = :id order by created_at desc limit 1",
            {"id": solicitud_id},
        )
        buro = self.repo.one(
            "select resultado, calificacion, dias_mora, en_lista_negra from buro_consultas where solicitud_id = :id order by created_at desc limit 1",
            {"id": solicitud_id},
        )
        if evaluacion and evaluacion["resultado"] == "NO_PROCEDE":
            raise HTTPException(status_code=400, detail="No se puede aprobar: pre-evaluacion NO_PROCEDE")
        if buro:
            if buro["en_lista_negra"]:
                raise HTTPException(status_code=400, detail="No se puede aprobar: cliente en lista de inhabilitados")
            if buro["resultado"] == "NO_APTO":
                raise HTTPException(status_code=400, detail="No se puede aprobar: buro no apto")
            if not permite_observado and buro["resultado"] == "OBSERVADO":
                raise HTTPException(status_code=400, detail="Buro observado requiere decision condicionada")

    def desembolsar(self, solicitud_id: str, user: AuthenticatedUser) -> dict:
        solicitud = self.solicitud_detalle(solicitud_id)["data"]
        if solicitud["estado"] not in {"APROBADO", "CONDICIONADO"}:
            raise HTTPException(status_code=400, detail="Solo se desembolsan solicitudes aprobadas o condicionadas")
        existing = self.repo.one("select * from creditos where solicitud_id = :id", {"id": solicitud_id})
        if existing is not None:
            raise HTTPException(status_code=409, detail="La solicitud ya fue desembolsada")
        monto_desembolso = solicitud.get("monto_aprobado") or solicitud["monto"]

        credito = self.repo.one(
            """
            insert into creditos (
              solicitud_id, cliente_id, producto_id, monto_aprobado, saldo_pendiente,
              plazo_meses, tea, fecha_desembolso
            )
            values (
              :solicitud_id, :cliente_id, :producto_id, :monto, :monto, :plazo, :tea,
              coalesce(:fecha_desembolso, current_date)
            )
            returning *
            """,
            {
                "solicitud_id": solicitud_id,
                "cliente_id": solicitud["cliente_id"],
                "producto_id": solicitud["producto_id"],
                "monto": monto_desembolso,
                "plazo": solicitud["plazo_meses"],
                "tea": solicitud["tea"],
                "fecha_desembolso": solicitud.get("fecha_desembolso"),
            },
        )
        simulacion = simular_credito(
            SimulacionCreditoRequest(monto=monto_desembolso, plazo_meses=solicitud["plazo_meses"], tea=solicitud["tea"])
        )
        for cuota in simulacion.cronograma:
            base_fecha = solicitud.get("fecha_desembolso") or date.today()
            dia_pago = solicitud.get("dia_pago") or base_fecha.day
            vencimiento = base_fecha + relativedelta(months=cuota.numero_cuota)
            vencimiento = vencimiento.replace(day=min(dia_pago, 28))
            self.repo.execute(
                """
                insert into cronograma_credito (credito_id, numero_cuota, fecha_vencimiento, capital, interes, cuota, saldo)
                values (:credito_id, :numero, :fecha, :capital, :interes, :cuota, :saldo)
                """,
                {
                    "credito_id": credito["id"],
                    "numero": cuota.numero_cuota,
                    "fecha": vencimiento,
                    "capital": cuota.capital,
                    "interes": cuota.interes,
                    "cuota": cuota.cuota,
                    "saldo": cuota.saldo,
                },
            )
        self.repo.execute(
            """
            insert into movimientos (cliente_id, credito_id, tipo, descripcion, monto)
            values (:cliente_id, :credito_id, 'DESEMBOLSO', 'Desembolso de credito BanBif', :monto)
            """,
            {"cliente_id": solicitud["cliente_id"], "credito_id": credito["id"], "monto": monto_desembolso},
        )
        self.repo.execute(
            """
            insert into desembolsos (solicitud_id, credito_id, monto, fecha_desembolso, dia_pago)
            values (:solicitud_id, :credito_id, :monto, :fecha_desembolso, :dia_pago)
            on conflict (solicitud_id) do nothing
            """,
            {
                "solicitud_id": solicitud_id,
                "credito_id": credito["id"],
                "monto": monto_desembolso,
                "fecha_desembolso": credito["fecha_desembolso"],
                "dia_pago": solicitud.get("dia_pago") or credito["fecha_desembolso"].day,
            },
        )
        data = self.repo.one(
            """
            update solicitudes_credito
            set estado = 'DESEMBOLSADO',
                monto_aprobado = :monto,
                fecha_desembolso = coalesce(fecha_desembolso, :fecha_desembolso),
                dia_pago = coalesce(dia_pago, :dia_pago),
                cuota_mensual_final = :cuota,
                updated_at = now()
            where id = :id returning *
            """,
            {
                "id": solicitud_id,
                "monto": monto_desembolso,
                "fecha_desembolso": credito["fecha_desembolso"],
                "dia_pago": solicitud.get("dia_pago") or credito["fecha_desembolso"].day,
                "cuota": simulacion.cuota,
            },
        )
        self.repo.create_notification(data["cliente_id"], "Credito desembolsado", f"Tu credito {data['expediente']} ya fue desembolsado.")
        self.repo.create_sync_outbox("CREDITO_DESEMBOLSADO", "creditos", credito["id"], credito)
        self.repo.execute(
            "insert into sync_log (resultado, error) values ('OK', 'Desembolso promovido a tablas espejo cr_*')"
        )
        self.repo.execute("insert into cr_clientes select * from clientes where id = :id on conflict do nothing", {"id": data["cliente_id"]})
        self.repo.execute("insert into cr_creditos select * from creditos where id = :id on conflict do nothing", {"id": credito["id"]})
        self.repo.execute("insert into cr_cronograma select * from cronograma_credito where credito_id = :id on conflict do nothing", {"id": credito["id"]})
        self.repo.execute("insert into cr_movimientos select * from movimientos where credito_id = :id on conflict do nothing", {"id": credito["id"]})
        self._replicar_desembolso_a_clientes(data, credito, simulacion.cronograma)
        self.db.commit()
        if self.clientes_db is not self.db:
            self.clientes_db.commit()
        return {"success": True, "data": {"solicitud": data, "credito": credito, "cronograma": simulacion.cronograma}}

    def _actualizar_solicitud_cliente(self, solicitud: dict) -> None:
        cliente = self._cliente_operativo(solicitud["cliente_id"])
        if cliente is None:
            return
        self._asegurar_cliente_en_clientes(cliente)
        self._asegurar_solicitud_en_clientes(solicitud)
        self.clientes_repo.execute(
            """
            update solicitudes_credito
            set estado = :estado,
                motivo_rechazo = :motivo_rechazo,
                condicion = :condicion,
                monto_aprobado = :monto_aprobado,
                decision_comite = :decision_comite,
                fecha_desembolso = :fecha_desembolso,
                dia_pago = :dia_pago,
                cuota_mensual_final = :cuota_mensual_final,
                updated_at = now()
            where id = :id
            """,
            {
                "id": solicitud["id"],
                "estado": solicitud["estado"],
                "motivo_rechazo": solicitud.get("motivo_rechazo"),
                "condicion": solicitud.get("condicion"),
                "monto_aprobado": solicitud.get("monto_aprobado"),
                "decision_comite": solicitud.get("decision_comite"),
                "fecha_desembolso": solicitud.get("fecha_desembolso"),
                "dia_pago": solicitud.get("dia_pago"),
                "cuota_mensual_final": solicitud.get("cuota_mensual_final"),
            },
        )
        titulo = {
            "APROBADO": "Credito aprobado",
            "RECHAZADO": "Solicitud rechazada",
            "CONDICIONADO": "Solicitud condicionada",
            "DESEMBOLSADO": "Credito desembolsado",
        }.get(solicitud["estado"], "Solicitud actualizada")
        self.clientes_repo.create_notification(solicitud["cliente_id"], titulo, f"Expediente {solicitud['expediente']}: {solicitud['estado']}.")

    def _replicar_desembolso_a_clientes(self, solicitud: dict, credito: dict, cronograma: list) -> None:
        cliente = self._cliente_operativo(solicitud["cliente_id"])
        if cliente is None:
            return
        self._asegurar_cliente_en_clientes(cliente)
        self._asegurar_solicitud_en_clientes(solicitud)
        self.clientes_repo.execute(
            """
            insert into creditos (
              id, solicitud_id, cliente_id, producto_id, monto_aprobado, saldo_pendiente,
              plazo_meses, tea, estado, fecha_desembolso, created_at
            )
            values (
              :id, :solicitud_id, :cliente_id, :producto_id, :monto, :saldo, :plazo,
              :tea, :estado, :fecha_desembolso, now()
            )
            on conflict (id) do nothing
            """,
            {
                "id": credito["id"],
                "solicitud_id": solicitud["id"],
                "cliente_id": solicitud["cliente_id"],
                "producto_id": self._producto_cliente_id(solicitud["producto_id"]),
                "monto": credito["monto_aprobado"],
                "saldo": credito["saldo_pendiente"],
                "plazo": credito["plazo_meses"],
                "tea": credito["tea"],
                "estado": credito["estado"],
                "fecha_desembolso": credito["fecha_desembolso"],
            },
        )
        for cuota in cronograma:
            self.clientes_repo.execute(
                """
                insert into cronograma_credito (credito_id, numero_cuota, fecha_vencimiento, capital, interes, cuota, saldo)
                values (:credito_id, :numero, current_date + (:numero || ' months')::interval, :capital, :interes, :cuota, :saldo)
                on conflict (credito_id, numero_cuota) do nothing
                """,
                {
                    "credito_id": credito["id"],
                    "numero": cuota.numero_cuota,
                    "capital": cuota.capital,
                    "interes": cuota.interes,
                    "cuota": cuota.cuota,
                    "saldo": cuota.saldo,
                },
            )
        self.clientes_repo.execute(
            """
            insert into movimientos (cliente_id, credito_id, tipo, descripcion, monto)
            values (:cliente_id, :credito_id, 'DESEMBOLSO', 'Desembolso de credito BanBif', :monto)
            """,
            {"cliente_id": solicitud["cliente_id"], "credito_id": credito["id"], "monto": credito["monto_aprobado"]},
        )
        self._actualizar_solicitud_cliente(solicitud)
        self.clientes_repo.create_sync_outbox("CREDITO_DESEMBOLSADO", "creditos", credito["id"], credito)

    def _cliente_operativo(self, cliente_id: str) -> dict | None:
        return self.repo.one(
            """
            select c.*, u.id as usuario_id, u.documento as usuario_documento, u.codigo_empleado,
                   u.email, u.nombre, u.password_hash, u.activo as usuario_activo
            from clientes c
            join usuarios u on u.id = c.usuario_id
            where c.id = :id
            """,
            {"id": cliente_id},
        )

    def _asegurar_cliente_en_clientes(self, cliente: dict) -> None:
        self.clientes_repo.execute(
            """
            insert into usuarios (id, rol_id, documento, codigo_empleado, email, nombre, password_hash, activo)
            values (
              :id,
              (select id from roles where codigo = 'CLIENTE'),
              :documento,
              :codigo_empleado,
              :email,
              :nombre,
              :password_hash,
              :activo
            )
            on conflict (id) do nothing
            """,
            {
                "id": cliente["usuario_id"],
                "documento": cliente["usuario_documento"],
                "codigo_empleado": cliente["codigo_empleado"],
                "email": cliente["email"],
                "nombre": cliente["nombre"],
                "password_hash": cliente["password_hash"],
                "activo": cliente["usuario_activo"],
            },
        )
        self.clientes_repo.execute(
            """
            insert into clientes (id, usuario_id, documento, telefono, correo, direccion, negocio_nombre, activo)
            values (:id, :usuario_id, :documento, :telefono, :correo, :direccion, :negocio, :activo)
            on conflict (id) do nothing
            """,
            {
                "id": cliente["id"],
                "usuario_id": cliente["usuario_id"],
                "documento": cliente["documento"],
                "telefono": cliente["telefono"],
                "correo": cliente["correo"],
                "direccion": cliente["direccion"],
                "negocio": cliente["negocio_nombre"],
                "activo": cliente["activo"],
            },
        )

    def _asegurar_solicitud_en_clientes(self, solicitud: dict) -> None:
        self.clientes_repo.execute(
            """
            insert into solicitudes_credito (
              id, expediente, cliente_id, asesor_id, producto_id, canal, estado, monto, plazo_meses, tea,
              destino, garantia, seguro_desgravamen, motivo_rechazo, condicion, caso_numero,
              ingresos_mensuales, gastos_mensuales, cuota_referencia, monto_aprobado,
              decision_comite, fecha_desembolso, dia_pago, cuota_mensual_final
            )
            values (
              :id, :expediente, :cliente_id, null, :producto_id, :canal, :estado, :monto, :plazo,
              :tea, :destino, :garantia, :seguro, :motivo_rechazo, :condicion, :caso_numero,
              :ingresos_mensuales, :gastos_mensuales, :cuota_referencia, :monto_aprobado,
              :decision_comite, :fecha_desembolso, :dia_pago, :cuota_mensual_final
            )
            on conflict (id) do nothing
            """,
            {
                "id": solicitud["id"],
                "expediente": solicitud["expediente"],
                "cliente_id": solicitud["cliente_id"],
                "producto_id": self._producto_cliente_id(solicitud["producto_id"]),
                "canal": solicitud["canal"],
                "estado": solicitud["estado"],
                "monto": solicitud["monto"],
                "plazo": solicitud["plazo_meses"],
                "tea": solicitud["tea"],
                "destino": solicitud["destino"],
                "garantia": solicitud["garantia"],
                "seguro": solicitud["seguro_desgravamen"],
                "motivo_rechazo": solicitud.get("motivo_rechazo"),
                "condicion": solicitud.get("condicion"),
                "caso_numero": solicitud.get("caso_numero"),
                "ingresos_mensuales": solicitud.get("ingresos_mensuales"),
                "gastos_mensuales": solicitud.get("gastos_mensuales"),
                "cuota_referencia": solicitud.get("cuota_referencia"),
                "monto_aprobado": solicitud.get("monto_aprobado"),
                "decision_comite": solicitud.get("decision_comite"),
                "fecha_desembolso": solicitud.get("fecha_desembolso"),
                "dia_pago": solicitud.get("dia_pago"),
                "cuota_mensual_final": solicitud.get("cuota_mensual_final"),
            },
        )

    def _producto_cliente_id(self, ventas_producto_id: str | None) -> str | None:
        if ventas_producto_id is None:
            return None
        producto = self.repo.one("select codigo from productos_credito where id = :id", {"id": ventas_producto_id})
        if producto is None:
            return None
        producto_cliente = self.clientes_repo.product_by_code(producto["codigo"])
        return producto_cliente["id"] if producto_cliente else None

    def reportes(self) -> dict:
        por_estado = self.repo.many("select estado, count(*) as total from solicitudes_credito group by estado order by estado")
        productividad = self.repo.many(
            """
            select ua.nombre as asesor, count(s.id) as solicitudes, coalesce(sum(s.monto), 0) as monto
            from asesores a
            join usuarios ua on ua.id = a.usuario_id
            left join solicitudes_credito s on s.asesor_id = a.id
            group by ua.nombre
            order by solicitudes desc
            """
        )
        return {"success": True, "data": {"por_estado": por_estado, "productividad": productividad}}

    def usuarios(self) -> dict:
        data = self.repo.many(
            """
            select u.id, u.documento, u.codigo_empleado, u.email, u.nombre, u.activo,
                   u.failed_login_attempts, u.locked_until, u.last_login_at, r.codigo as rol
            from usuarios u join roles r on r.id = u.rol_id
            order by u.created_at desc
            """
        )
        return {"success": True, "data": data}

    def crear_usuario(self, payload: UsuarioCreate) -> dict:
        data = self.repo.one(
            """
            insert into usuarios (rol_id, documento, codigo_empleado, email, nombre, password_hash)
            values ((select id from roles where codigo = :rol), :documento, :codigo, :email, :nombre, :password_hash)
            returning id, documento, codigo_empleado, email, nombre, activo
            """,
            {
                "rol": payload.rol_codigo,
                "documento": payload.documento,
                "codigo": payload.codigo_empleado,
                "email": payload.email,
                "nombre": payload.nombre,
                "password_hash": hash_password(payload.password),
            },
        )
        self.db.commit()
        return {"success": True, "data": data}

    def actualizar_usuario(self, usuario_id: str, payload: UsuarioUpdate) -> dict:
        if payload.nombre is not None:
            self.repo.execute("update usuarios set nombre = :nombre, updated_at = now() where id = :id", {"id": usuario_id, "nombre": payload.nombre})
        if payload.activo is not None:
            self.repo.execute("update usuarios set activo = :activo, updated_at = now() where id = :id", {"id": usuario_id, "activo": payload.activo})
        if payload.reset_bloqueo:
            self.repo.execute(
                "update usuarios set failed_login_attempts = 0, locked_until = null, updated_at = now() where id = :id",
                {"id": usuario_id},
            )
        data = self.repo.one(
            "select id, documento, codigo_empleado, email, nombre, activo from usuarios where id = :id",
            {"id": usuario_id},
        )
        if data is None:
            raise HTTPException(status_code=404, detail="Usuario no encontrado")
        self.db.commit()
        return {"success": True, "data": data}

    def desactivar_usuario(self, usuario_id: str) -> dict:
        data = self.repo.one(
            "update usuarios set activo = false, updated_at = now() where id = :id returning id, nombre, activo",
            {"id": usuario_id},
        )
        if data is None:
            raise HTTPException(status_code=404, detail="Usuario no encontrado")
        self.db.commit()
        return {"success": True, "data": data}
