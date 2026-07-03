import json

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.repositories.banking_repository import BankingRepository
from app.schemas.auth import AuthenticatedUser
from app.schemas.banking import (
    BuroCreate,
    ClienteCreate,
    DocumentoCreate,
    FirmaCreate,
    GestionCobranzaCreate,
    PreEvaluacionCreate,
    SolicitudUpdate,
    SolicitudVentasCreate,
    VisitaCreate,
)


class VentasService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = BankingRepository(db)

    def _asesor(self, user: AuthenticatedUser) -> dict:
        if not user.asesor_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="El usuario no tiene perfil de asesor")
        asesor = self.repo.one("select * from asesores where id = :id and activo = true", {"id": user.asesor_id})
        if asesor is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asesor no encontrado")
        return asesor

    def dashboard(self, user: AuthenticatedUser) -> dict:
        asesor = self._asesor(user)
        data = self.repo.one(
            """
            select
              (select count(*) from cartera_diaria where asesor_id = :asesor_id and estado = 'PENDIENTE') as visitas_pendientes,
              (select count(*) from cartera_diaria where asesor_id = :asesor_id and estado = 'GESTIONADO') as gestionadas,
              (select count(*) from solicitudes_credito where asesor_id = :asesor_id and estado in ('ENVIADO','RECIBIDO_COMITE','EN_EVALUACION')) as solicitudes_en_evaluacion,
              (select coalesce(sum(monto), 0) from solicitudes_credito where asesor_id = :asesor_id) as monto_cartera
            """,
            {"asesor_id": asesor["id"]},
        )
        return {"success": True, "data": data}

    def cartera(self, user: AuthenticatedUser) -> dict:
        asesor = self._asesor(user)
        self.repo.execute(
            """
            insert into cartera_diaria (asesor_id, cliente_id, tipo, prioridad, estado, orden_visita)
            select s.asesor_id,
                   s.cliente_id,
                   'NUEVA_SOLICITUD',
                   case
                     when s.estado in ('ENVIADO', 'RECIBIDO_COMITE', 'EN_EVALUACION') then 1
                     when s.estado in ('CONDICIONADO', 'RECHAZADO') then 2
                     else 3
                   end,
                   'PENDIENTE',
                   row_number() over (order by coalesce(s.caso_numero, 999), s.created_at)::int
            from solicitudes_credito s
            where s.asesor_id = :asesor_id
              and not exists (
                select 1
                from cartera_diaria cd
                where cd.asesor_id = s.asesor_id
                  and cd.cliente_id = s.cliente_id
              )
            """,
            {"asesor_id": asesor["id"]},
        )
        self.db.commit()
        data = self.repo.many(
            """
            select cd.*,
                   c.documento,
                   c.direccion,
                   c.negocio_nombre,
                   u.nombre as cliente_nombre,
                   s.id as solicitud_id,
                   s.expediente,
                   s.estado as solicitud_estado,
                   s.monto as monto_referencial,
                   s.plazo_meses,
                   s.caso_numero,
                   s.decision_comite,
                   s.monto_aprobado,
                   s.motivo_rechazo,
                   s.condicion,
                   case
                     when cd.estado = 'GESTIONADO' and s.estado in ('ENVIADO', 'BORRADOR') then 'Pendiente de pre-evaluacion y buro'
                     when s.estado = 'ENVIADO' then 'Registrar visita y evaluar'
                     when s.estado = 'RECIBIDO_COMITE' then 'Seguimiento en comite'
                     when s.estado = 'EN_EVALUACION' then 'Esperar decision de comite'
                     when s.estado = 'CONDICIONADO' then 'Revisar condiciones'
                     when s.estado = 'RECHAZADO' then 'Comunicar resultado'
                     when s.estado = 'DESEMBOLSADO' then 'Seguimiento post desembolso'
                     else 'Completar gestion'
                   end as siguiente_accion
            from cartera_diaria cd
            join clientes c on c.id = cd.cliente_id
            join usuarios u on u.id = c.usuario_id
            left join lateral (
              select *
              from solicitudes_credito s
              where s.cliente_id = cd.cliente_id
                and (s.asesor_id = cd.asesor_id or s.asesor_id is null)
              order by s.created_at desc
              limit 1
            ) s on true
            where cd.asesor_id = :asesor_id
            order by cd.fecha desc, cd.orden_visita nulls last, cd.prioridad asc
            """,
            {"asesor_id": asesor["id"]},
        )
        return {"success": True, "data": data}

    def cartera_detalle(self, user: AuthenticatedUser, cartera_id: str) -> dict:
        asesor = self._asesor(user)
        item = self.repo.one(
            """
            select cd.*, c.documento, c.telefono, c.correo, c.direccion, c.negocio_nombre, u.nombre as cliente_nombre
            from cartera_diaria cd
            join clientes c on c.id = cd.cliente_id
            join usuarios u on u.id = c.usuario_id
            where cd.id = :id and cd.asesor_id = :asesor_id
            """,
            {"id": cartera_id, "asesor_id": asesor["id"]},
        )
        if item is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cartera no encontrada para el asesor")
        return {"success": True, "data": item}

    def registrar_visita(self, user: AuthenticatedUser, cartera_id: str, payload: VisitaCreate) -> dict:
        asesor = self._asesor(user)
        cartera = self.repo.one(
            "select * from cartera_diaria where id = :id and asesor_id = :asesor_id",
            {"id": cartera_id, "asesor_id": asesor["id"]},
        )
        if cartera is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cartera no encontrada para el asesor")
        visita = self.repo.one(
            """
            insert into visitas_cliente (cartera_id, asesor_id, resultado, observacion, latitud, longitud)
            values (:cartera_id, :asesor_id, :resultado, :observacion, :latitud, :longitud)
            returning *
            """,
            {
                "cartera_id": cartera_id,
                "asesor_id": asesor["id"],
                "resultado": payload.resultado,
                "observacion": payload.observacion,
                "latitud": payload.latitud,
                "longitud": payload.longitud,
            },
        )
        self.repo.execute(
            "update cartera_diaria set estado = 'GESTIONADO' where id = :id",
            {"id": cartera_id},
        )
        self.db.commit()
        return {"success": True, "data": visita}

    def ficha_cliente(self, user: AuthenticatedUser, cliente_id: str) -> dict:
        asesor = self._asesor(user)
        assigned = self.repo.one(
            "select id from cartera_diaria where cliente_id = :cliente_id and asesor_id = :asesor_id limit 1",
            {"cliente_id": cliente_id, "asesor_id": asesor["id"]},
        )
        if assigned is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cliente no asignado al asesor")
        cliente = self.repo.one(
            """
            select c.*, u.nombre from clientes c join usuarios u on u.id = c.usuario_id
            where c.id = :cliente_id
            """,
            {"cliente_id": cliente_id},
        )
        creditos = self.repo.many("select * from creditos where cliente_id = :cliente_id", {"cliente_id": cliente_id})
        movimientos = self.repo.many(
            "select * from movimientos where cliente_id = :cliente_id order by fecha desc limit 20",
            {"cliente_id": cliente_id},
        )
        negocio = self.repo.one("select * from negocios where cliente_id = :cliente_id order by created_at desc limit 1", {"cliente_id": cliente_id})
        solicitud = self.repo.one("select * from solicitudes_credito where cliente_id = :cliente_id order by created_at desc limit 1", {"cliente_id": cliente_id})
        return {"success": True, "data": {"cliente": cliente, "negocio": negocio, "solicitud": solicitud, "creditos": creditos, "movimientos": movimientos}}

    def crear_cliente(self, user: AuthenticatedUser, payload: ClienteCreate) -> dict:
        asesor = self._asesor(user)
        usuario = self.repo.one(
            """
            insert into usuarios (rol_id, documento, email, nombre, password_hash)
            values ((select id from roles where codigo = 'CLIENTE'), :documento, :correo, :nombre, crypt(:password, gen_salt('bf')))
            returning *
            """,
            {"documento": payload.documento, "correo": payload.correo, "nombre": payload.nombre, "password": "Banbif123"},
        )
        cliente = self.repo.one(
            """
            insert into clientes (usuario_id, documento, telefono, correo, direccion, negocio_nombre)
            values (:usuario_id, :documento, :telefono, :correo, :direccion, :negocio)
            returning *
            """,
            {
                "usuario_id": usuario["id"],
                "documento": payload.documento,
                "telefono": payload.telefono,
                "correo": payload.correo,
                "direccion": payload.direccion,
                "negocio": payload.negocio_nombre,
            },
        )
        self.repo.one(
            """
            insert into cartera_diaria (asesor_id, cliente_id, tipo, prioridad, estado)
            values (:asesor_id, :cliente_id, 'NUEVA_SOLICITUD', 2, 'PENDIENTE')
            returning *
            """,
            {"asesor_id": asesor["id"], "cliente_id": cliente["id"]},
        )
        self.db.commit()
        return {"success": True, "data": cliente}

    def crear_solicitud(self, user: AuthenticatedUser, payload: SolicitudVentasCreate) -> dict:
        asesor = self._asesor(user)
        assigned = self.repo.one(
            "select id from cartera_diaria where cliente_id = :cliente_id and asesor_id = :asesor_id limit 1",
            {"cliente_id": payload.cliente_id, "asesor_id": asesor["id"]},
        )
        if assigned is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cliente no asignado al asesor")
        producto = self.repo.product_by_code(payload.producto_codigo)
        if producto is None:
            raise HTTPException(status_code=404, detail="Producto no encontrado")
        expediente = self.repo.next_expediente()
        solicitud = self.repo.one(
            """
            insert into solicitudes_credito (
              expediente, cliente_id, asesor_id, producto_id, canal, estado, monto, plazo_meses, tea,
              destino, garantia, seguro_desgravamen
            )
            values (:expediente, :cliente_id, :asesor_id, :producto_id, 'VENTAS', 'BORRADOR', :monto, :plazo, :tea,
                    :destino, :garantia, :seguro)
            returning *
            """,
            {
                "expediente": expediente,
                "cliente_id": payload.cliente_id,
                "asesor_id": asesor["id"],
                "producto_id": producto["id"],
                "monto": payload.monto,
                "plazo": payload.plazo_meses,
                "tea": payload.tea,
                "destino": payload.destino,
                "garantia": payload.garantia,
                "seguro": payload.seguro_desgravamen,
            },
        )
        self.repo.create_sync_outbox("SOLICITUD_CREDITO_BORRADOR", "solicitudes_credito", solicitud["id"], solicitud)
        self.db.commit()
        return {"success": True, "data": solicitud}

    def solicitudes(self, user: AuthenticatedUser) -> dict:
        asesor = self._asesor(user)
        data = self.repo.many(
            """
            select s.*, u.nombre as cliente_nombre, c.documento
            from solicitudes_credito s
            join clientes c on c.id = s.cliente_id
            join usuarios u on u.id = c.usuario_id
            where s.asesor_id = :asesor_id
               or exists (
                 select 1 from cartera_diaria cd
                 where cd.cliente_id = s.cliente_id and cd.asesor_id = :asesor_id
               )
            order by s.created_at desc
            """,
            {"asesor_id": asesor["id"]},
        )
        return {"success": True, "data": data}

    def reportes(self, user: AuthenticatedUser) -> dict:
        asesor = self._asesor(user)
        data = self.repo.one(
            """
            select
              count(*) as solicitudes,
              count(*) filter (where estado = 'DESEMBOLSADO') as desembolsadas,
              count(*) filter (where estado = 'RECHAZADO') as rechazadas,
              coalesce(sum(monto_aprobado) filter (where estado = 'DESEMBOLSADO'), 0) as monto_desembolsado
            from solicitudes_credito
            where asesor_id = :asesor_id
            """,
            {"asesor_id": asesor["id"]},
        )
        return {"success": True, "data": data}

    def cobranza(self, user: AuthenticatedUser) -> dict:
        asesor = self._asesor(user)
        data = self.repo.many(
            """
            select c.id as cliente_id, u.nombre as cliente_nombre, c.documento,
                   cr.id as credito_id, cr.saldo_pendiente, cr.estado,
                   coalesce(max(cc.fecha_vencimiento) filter (where cc.estado <> 'PAGADO' and cc.fecha_vencimiento < current_date), current_date) as ultima_fecha_vencida,
                   greatest(0, current_date - coalesce(min(cc.fecha_vencimiento) filter (where cc.estado <> 'PAGADO' and cc.fecha_vencimiento < current_date), current_date)) as dias_atraso
            from cartera_diaria cd
            join clientes c on c.id = cd.cliente_id
            join usuarios u on u.id = c.usuario_id
            join creditos cr on cr.cliente_id = c.id
            left join cronograma_credito cc on cc.credito_id = cr.id
            where cd.asesor_id = :asesor_id and cr.saldo_pendiente > 0
            group by c.id, u.nombre, c.documento, cr.id, cr.saldo_pendiente, cr.estado
            order by dias_atraso desc, u.nombre
            """,
            {"asesor_id": asesor["id"]},
        )
        return {"success": True, "data": data}

    def registrar_gestion_cobranza(self, user: AuthenticatedUser, payload: GestionCobranzaCreate) -> dict:
        asesor = self._asesor(user)
        assigned = self.repo.one(
            "select id from cartera_diaria where cliente_id = :cliente_id and asesor_id = :asesor_id limit 1",
            {"cliente_id": payload.cliente_id, "asesor_id": asesor["id"]},
        )
        if assigned is None:
            raise HTTPException(status_code=403, detail="Cliente no asignado al asesor")
        data = {
            "asesor_id": asesor["id"],
            "cliente_id": payload.cliente_id,
            "credito_id": payload.credito_id,
            "accion": payload.accion,
            "resultado": payload.resultado,
            "observacion": payload.observacion,
        }
        self.repo.create_sync_outbox("COBRANZA_GESTION_REGISTRADA", "creditos", payload.credito_id or payload.cliente_id, data)
        self.db.commit()
        return {"success": True, "data": data}

    def solicitud_detalle(self, user: AuthenticatedUser, solicitud_id: str) -> dict:
        asesor = self._asesor(user)
        solicitud = self.repo.one(
            """
            select s.* from solicitudes_credito s
            where s.id = :id
              and (s.asesor_id = :asesor_id or exists (
                select 1 from cartera_diaria cd where cd.cliente_id = s.cliente_id and cd.asesor_id = :asesor_id
              ))
            """,
            {"id": solicitud_id, "asesor_id": asesor["id"]},
        )
        if solicitud is None:
            raise HTTPException(status_code=404, detail="Solicitud no encontrada para el asesor")
        return {"success": True, "data": solicitud}

    def actualizar_solicitud(self, user: AuthenticatedUser, solicitud_id: str, payload: SolicitudUpdate) -> dict:
        self.solicitud_detalle(user, solicitud_id)
        updates = payload.model_dump(exclude_none=True)
        if not updates:
            return self.solicitud_detalle(user, solicitud_id)
        allowed = {key: value for key, value in updates.items() if key in {"monto", "plazo_meses", "destino", "garantia", "seguro_desgravamen", "tea"}}
        set_clause = ", ".join(f"{key} = :{key}" for key in allowed)
        params = {**allowed, "id": solicitud_id}
        solicitud = self.repo.one(f"update solicitudes_credito set {set_clause}, updated_at = now() where id = :id returning *", params)
        self.db.commit()
        return {"success": True, "data": solicitud}

    def pre_evaluacion(self, user: AuthenticatedUser, solicitud_id: str, payload: PreEvaluacionCreate) -> dict:
        self.solicitud_detalle(user, solicitud_id)
        capacidad = payload.ingresos_mensuales - payload.gastos_mensuales
        ratio = payload.cuota_estimada / capacidad if capacidad > 0 else 999
        resultado = "APTO" if ratio <= 0.45 else "REVISAR" if ratio <= 0.75 else "NO_PROCEDE"
        puntaje = 85 if resultado == "APTO" else 60 if resultado == "REVISAR" else 35
        data = self.repo.one(
            """
            insert into evaluaciones_credito (
              solicitud_id, capacidad_pago, ingresos_mensuales, gastos_mensuales,
              cuota_estimada, ratio_cuota_capacidad, puntaje, resultado, observacion
            )
            values (
              :solicitud_id, :capacidad, :ingresos, :gastos,
              :cuota, :ratio, :puntaje, :resultado, :observacion
            )
            returning *
            """,
            {
                "solicitud_id": solicitud_id,
                "capacidad": capacidad,
                "ingresos": payload.ingresos_mensuales,
                "gastos": payload.gastos_mensuales,
                "cuota": payload.cuota_estimada,
                "ratio": ratio,
                "puntaje": puntaje,
                "resultado": resultado,
                "observacion": payload.observacion,
            },
        )
        self.repo.create_sync_outbox("PRE_EVALUACION_REALIZADA", "evaluaciones_credito", data["id"], data)
        self.db.commit()
        return {"success": True, "data": data}

    def buro(self, user: AuthenticatedUser, solicitud_id: str, payload: BuroCreate) -> dict:
        self.solicitud_detalle(user, solicitud_id)
        resultado = "NO_APTO" if payload.en_lista_negra or payload.calificacion in {"DUDOSO", "PERDIDA"} else "OBSERVADO" if payload.calificacion != "NORMAL" else "APTO"
        data = self.repo.one(
            """
            insert into buro_consultas (
              solicitud_id, calificacion, entidades_deuda, deuda_total, dias_mora,
              en_lista_negra, resultado
            )
            values (
              :solicitud_id, :calificacion, :entidades, :deuda, :mora,
              :lista, :resultado
            )
            returning *
            """,
            {
                "solicitud_id": solicitud_id,
                "calificacion": payload.calificacion,
                "entidades": payload.entidades_deuda,
                "deuda": payload.deuda_total,
                "mora": payload.dias_mora,
                "lista": payload.en_lista_negra,
                "resultado": resultado,
            },
        )
        self.repo.create_sync_outbox("BURO_CONSULTADO", "buro_consultas", data["id"], data)
        self.db.commit()
        return {"success": True, "data": data}

    def documento(self, user: AuthenticatedUser, solicitud_id: str, payload: DocumentoCreate) -> dict:
        self.solicitud_detalle(user, solicitud_id)
        data = self.repo.one(
            """
            insert into documentos_solicitud (solicitud_id, tipo, storage_path, metadata_json, validado)
            values (:solicitud_id, :tipo, :storage_path, cast(:metadata as jsonb), true)
            returning *
            """,
            {"solicitud_id": solicitud_id, "tipo": payload.tipo, "storage_path": payload.storage_path, "metadata": json.dumps(payload.metadata)},
        )
        self.repo.create_sync_outbox("DOCUMENTOS_ADJUNTADOS", "documentos_solicitud", data["id"], data)
        self.db.commit()
        return {"success": True, "data": data}

    def firma(self, user: AuthenticatedUser, solicitud_id: str, payload: FirmaCreate) -> dict:
        self.solicitud_detalle(user, solicitud_id)
        data = self.repo.one(
            """
            insert into firmas_solicitud (solicitud_id, storage_path, consentimiento)
            values (:solicitud_id, :storage_path, :consentimiento)
            returning *
            """,
            {"solicitud_id": solicitud_id, "storage_path": payload.storage_path, "consentimiento": payload.consentimiento},
        )
        self.repo.create_sync_outbox("FIRMA_CAPTURADA", "firmas_solicitud", data["id"], data)
        self.db.commit()
        return {"success": True, "data": data}

    def enviar_comite(self, user: AuthenticatedUser, solicitud_id: str) -> dict:
        detalle = self.solicitud_detalle(user, solicitud_id)["data"]
        asesor = self._asesor(user)
        visita = self.repo.one(
            "select id from visitas_cliente where asesor_id = :asesor_id and cartera_id in (select id from cartera_diaria where cliente_id = :cliente_id) limit 1",
            {"asesor_id": asesor["id"], "cliente_id": detalle["cliente_id"]},
        )
        evaluacion = self.repo.one("select id from evaluaciones_credito where solicitud_id = :id limit 1", {"id": solicitud_id})
        buro = self.repo.one("select id from buro_consultas where solicitud_id = :id limit 1", {"id": solicitud_id})
        documento = self.repo.one("select id from documentos_solicitud where solicitud_id = :id and validado = true limit 1", {"id": solicitud_id})
        firma = self.repo.one("select id from firmas_solicitud where solicitud_id = :id and consentimiento = true limit 1", {"id": solicitud_id})
        if visita is None or evaluacion is None or buro is None or documento is None or firma is None:
            raise HTTPException(
                status_code=400,
                detail="No se puede enviar a comite sin visita, preevaluacion, buro, documentos y firma",
            )
        self.repo.execute(
            "update solicitudes_credito set estado = 'RECIBIDO_COMITE', asesor_id = :asesor_id, updated_at = now() where id = :id",
            {"id": solicitud_id, "asesor_id": asesor["id"]},
        )
        solicitud = self.repo.one(
            "update solicitudes_credito set estado = 'EN_EVALUACION', updated_at = now() where id = :id returning *",
            {"id": solicitud_id},
        )
        self.repo.create_sync_outbox("EXPEDIENTE_ENVIADO_COMITE", "solicitudes_credito", solicitud_id, solicitud)
        self.db.commit()
        return {"success": True, "data": solicitud}
