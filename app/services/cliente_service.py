from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.repositories.banking_repository import BankingRepository
from app.schemas.auth import AuthenticatedUser
from app.schemas.banking import PagoCreditoCreate, SolicitudClienteCreate


class ClienteService:
    def __init__(self, db: Session, ventas_db: Session | None = None):
        self.db = db
        self.repo = BankingRepository(db)
        self.ventas_db = ventas_db or db
        self.ventas_repo = BankingRepository(self.ventas_db)

    def _cliente(self, user: AuthenticatedUser) -> dict:
        cliente_id = user.cliente_id
        if not cliente_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="El usuario no tiene perfil de cliente")
        cliente = self.repo.one("select * from clientes where id = :id and activo = true", {"id": cliente_id})
        if cliente is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cliente no encontrado")
        return cliente

    def perfil(self, user: AuthenticatedUser) -> dict:
        cliente = self._cliente(user)
        return {"success": True, "data": cliente}

    def dashboard(self, user: AuthenticatedUser) -> dict:
        cliente = self._cliente(user)
        data = self.repo.one(
            """
            select
              (select coalesce(sum(saldo), 0) from cuentas where cliente_id = :id) as saldo_total,
              (select count(*) from solicitudes_credito where cliente_id = :id and estado <> 'RECHAZADO') as solicitudes_activas,
              (select count(*) from creditos where cliente_id = :id) as creditos,
              (select count(*) from notificaciones where cliente_id = :id and leido = false) as notificaciones
            """,
            {"id": cliente["id"]},
        )
        return {"success": True, "data": data}

    def cuentas(self, user: AuthenticatedUser) -> dict:
        cliente = self._cliente(user)
        data = self.repo.many("select * from cuentas where cliente_id = :id order by numero_cuenta", {"id": cliente["id"]})
        return {"success": True, "data": data}

    def tarjetas(self, user: AuthenticatedUser) -> dict:
        cliente = self._cliente(user)
        data = self.repo.many("select * from tarjetas where cliente_id = :id order by tipo", {"id": cliente["id"]})
        return {"success": True, "data": data}

    def creditos(self, user: AuthenticatedUser) -> dict:
        cliente = self._cliente(user)
        data = self.repo.many(
            """
            select cr.*, pc.nombre as producto
            from creditos cr
            left join productos_credito pc on pc.id = cr.producto_id
            where cr.cliente_id = :id
            order by cr.created_at desc
            """,
            {"id": cliente["id"]},
        )
        return {"success": True, "data": data}

    def cronograma(self, user: AuthenticatedUser, credito_id: str) -> dict:
        cliente = self._cliente(user)
        credito = self.repo.one(
            "select id from creditos where id = :credito_id and cliente_id = :cliente_id",
            {"credito_id": credito_id, "cliente_id": cliente["id"]},
        )
        if credito is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Credito no encontrado para el cliente")
        data = self.repo.many(
            "select * from cronograma_credito where credito_id = :credito_id order by numero_cuota",
            {"credito_id": credito_id},
        )
        return {"success": True, "data": data}

    def pagar_credito(self, user: AuthenticatedUser, payload: PagoCreditoCreate) -> dict:
        cliente = self._cliente(user)
        credito = self.repo.one(
            """
            select *
            from creditos
            where id = :credito_id and cliente_id = :cliente_id
            for update
            """,
            {"credito_id": payload.credito_id, "cliente_id": cliente["id"]},
        )
        if credito is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Credito no encontrado para el cliente")
        if credito["estado"] != "VIGENTE" or float(credito["saldo_pendiente"]) <= 0:
            raise HTTPException(status_code=400, detail="El credito no tiene saldo pendiente de pago")

        cuota = self._cuota_a_pagar(payload.credito_id, payload.numero_cuota)
        monto = round(float(payload.monto), 2)
        saldo_actual = round(float(credito["saldo_pendiente"]), 2)
        if monto > saldo_actual:
            raise HTTPException(status_code=400, detail="El monto de pago no puede superar el saldo pendiente")
        if cuota is not None and monto + 0.01 < round(float(cuota["cuota"]), 2):
            raise HTTPException(status_code=400, detail="El pago debe cubrir la cuota seleccionada")

        nuevo_saldo = round(max(saldo_actual - monto, 0), 2)
        nuevo_estado_credito = "CANCELADO" if nuevo_saldo == 0 else "VIGENTE"
        credito_actualizado = self.repo.one(
            """
            update creditos
            set saldo_pendiente = :saldo, estado = :estado
            where id = :credito_id
            returning *
            """,
            {"saldo": nuevo_saldo, "estado": nuevo_estado_credito, "credito_id": payload.credito_id},
        )

        cuota_actualizada = None
        if cuota is not None:
            cuota_actualizada = self.repo.one(
                """
                update cronograma_credito
                set estado = 'PAGADO'
                where id = :id
                returning *
                """,
                {"id": cuota["id"]},
            )

        movimiento = self.repo.one(
            """
            insert into movimientos (cliente_id, credito_id, tipo, descripcion, monto)
            values (:cliente_id, :credito_id, 'PAGO_CREDITO', :descripcion, :monto)
            returning *
            """,
            {
                "cliente_id": cliente["id"],
                "credito_id": payload.credito_id,
                "descripcion": f"Pago de cuota {cuota['numero_cuota'] if cuota else 'extraordinario'}",
                "monto": -monto,
            },
        )
        self.repo.create_notification(
            cliente["id"],
            "Pago registrado",
            f"Registramos tu pago de S/ {monto:,.2f}. Saldo pendiente: S/ {nuevo_saldo:,.2f}.",
        )
        self.repo.create_sync_outbox(
            "PAGO_CREDITO_REGISTRADO",
            "creditos",
            payload.credito_id,
            {
                "credito_id": payload.credito_id,
                "cliente_id": cliente["id"],
                "monto": monto,
                "saldo_pendiente": nuevo_saldo,
                "numero_cuota": cuota["numero_cuota"] if cuota else None,
            },
        )
        self.db.commit()
        return {
            "success": True,
            "data": {
                "credito": credito_actualizado,
                "cuota": cuota_actualizada,
                "movimiento": movimiento,
            },
        }

    def _cuota_a_pagar(self, credito_id: str, numero_cuota: int | None) -> dict | None:
        if numero_cuota is not None:
            cuota = self.repo.one(
                """
                select *
                from cronograma_credito
                where credito_id = :credito_id and numero_cuota = :numero_cuota
                """,
                {"credito_id": credito_id, "numero_cuota": numero_cuota},
            )
            if cuota is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cuota no encontrada")
            if cuota["estado"] == "PAGADO":
                raise HTTPException(status_code=400, detail="La cuota seleccionada ya fue pagada")
            return cuota
        return self.repo.one(
            """
            select *
            from cronograma_credito
            where credito_id = :credito_id and estado <> 'PAGADO'
            order by numero_cuota
            limit 1
            """,
            {"credito_id": credito_id},
        )

    def movimientos(self, user: AuthenticatedUser) -> dict:
        cliente = self._cliente(user)
        data = self.repo.many(
            "select * from movimientos where cliente_id = :id order by fecha desc limit 100",
            {"id": cliente["id"]},
        )
        return {"success": True, "data": data}

    def notificaciones(self, user: AuthenticatedUser) -> dict:
        cliente = self._cliente(user)
        data = self.repo.many(
            "select * from notificaciones where cliente_id = :id order by created_at desc limit 100",
            {"id": cliente["id"]},
        )
        return {"success": True, "data": data}

    def solicitudes(self, user: AuthenticatedUser) -> dict:
        cliente = self._cliente(user)
        data = self.repo.many(
            """
            select *
            from solicitudes_credito
            where cliente_id = :id
            order by created_at desc
            """,
            {"id": cliente["id"]},
        )
        return {"success": True, "data": data}

    def crear_solicitud(self, user: AuthenticatedUser, payload: SolicitudClienteCreate) -> dict:
        cliente = self._cliente(user)
        producto = self.repo.product_by_code(payload.producto_codigo)
        if producto is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Producto de credito no encontrado")
        if not (producto["monto_min"] <= payload.monto <= producto["monto_max"]):
            raise HTTPException(status_code=400, detail="Monto fuera del rango permitido para el producto")
        if not (producto["plazo_min_meses"] <= payload.plazo_meses <= producto["plazo_max_meses"]):
            raise HTTPException(status_code=400, detail="Plazo fuera del rango permitido para el producto")
        if not (producto["tea_min"] <= payload.tea <= producto["tea_max"]):
            raise HTTPException(status_code=400, detail="TEA fuera del rango permitido para el producto")

        expediente = self.repo.next_expediente()
        asesor = self.repo.one("select id from asesores where activo = true order by created_at asc limit 1")
        solicitud = self.repo.one(
            """
            insert into solicitudes_credito (
              expediente, cliente_id, asesor_id, producto_id, canal, estado, monto, plazo_meses, tea,
              destino, garantia, seguro_desgravamen, ingresos_mensuales, gastos_mensuales
            )
            values (
              :expediente, :cliente_id, :asesor_id, :producto_id, 'CLIENTE', 'ENVIADO', :monto, :plazo,
              :tea, :destino, :garantia, :seguro, :ingresos, :gastos
            )
            returning *
            """,
            {
                "expediente": expediente,
                "cliente_id": cliente["id"],
                "asesor_id": asesor["id"] if asesor else None,
                "producto_id": producto["id"],
                "monto": payload.monto,
                "plazo": payload.plazo_meses,
                "tea": payload.tea,
                "destino": payload.destino,
                "garantia": payload.garantia,
                "seguro": payload.seguro_desgravamen,
                "ingresos": payload.ingresos_mensuales,
                "gastos": payload.gastos_mensuales,
            },
        )
        if payload.negocio_nombre:
            self.repo.execute(
                """
                insert into negocios (cliente_id, nombre, ingreso_mensual, gasto_mensual)
                values (:cliente_id, :nombre, coalesce(:ingresos, 0), coalesce(:gastos, 0))
                on conflict (cliente_id, nombre) do update set
                  ingreso_mensual = excluded.ingreso_mensual,
                  gasto_mensual = excluded.gasto_mensual,
                  updated_at = now()
                """,
                {
                    "cliente_id": cliente["id"],
                    "nombre": payload.negocio_nombre,
                    "ingresos": payload.ingresos_mensuales,
                    "gastos": payload.gastos_mensuales,
                },
            )
        if asesor is not None:
            self.repo.execute(
                """
                insert into cartera_diaria (asesor_id, cliente_id, tipo, prioridad, estado)
                values (:asesor_id, :cliente_id, 'NUEVA_SOLICITUD', 1, 'PENDIENTE')
                """,
                {"asesor_id": asesor["id"], "cliente_id": cliente["id"]},
            )
        self.repo.create_sync_outbox("SOLICITUD_CREDITO_CREADA", "solicitudes_credito", solicitud["id"], solicitud)
        self.repo.create_notification(cliente["id"], "Solicitud registrada", f"Tu expediente {expediente} fue enviado.")
        self._replicar_solicitud_a_ventas(cliente["id"], producto["codigo"], solicitud)
        self.db.commit()
        if self.ventas_db is not self.db:
            self.ventas_db.commit()
        return {"success": True, "data": solicitud}

    def _replicar_solicitud_a_ventas(self, cliente_id: str, producto_codigo: str, solicitud: dict) -> None:
        cliente = self.repo.one(
            """
            select c.*, u.id as usuario_id, u.rol_id, u.documento as usuario_documento, u.codigo_empleado,
                   u.email, u.nombre, u.password_hash, u.activo as usuario_activo
            from clientes c
            join usuarios u on u.id = c.usuario_id
            where c.id = :id
            """,
            {"id": cliente_id},
        )
        if cliente is None:
            return
        self.ventas_repo.execute(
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
        self.ventas_repo.execute(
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
        producto_ventas = self.ventas_repo.product_by_code(producto_codigo)
        asesor = self.ventas_repo.one("select id from asesores where activo = true order by created_at asc limit 1")
        self.ventas_repo.execute(
            """
            insert into solicitudes_credito (
              id, expediente, cliente_id, asesor_id, producto_id, canal, estado, monto, plazo_meses, tea,
              destino, garantia, seguro_desgravamen, ingresos_mensuales, gastos_mensuales, created_at, updated_at
            )
            values (
              :id, :expediente, :cliente_id, :asesor_id, :producto_id, :canal, :estado, :monto, :plazo,
              :tea, :destino, :garantia, :seguro, :ingresos, :gastos, now(), now()
            )
            on conflict (id) do nothing
            """,
            {
                "id": solicitud["id"],
                "expediente": solicitud["expediente"],
                "cliente_id": solicitud["cliente_id"],
                "asesor_id": asesor["id"] if asesor else None,
                "producto_id": producto_ventas["id"] if producto_ventas else None,
                "canal": solicitud["canal"],
                "estado": solicitud["estado"],
                "monto": solicitud["monto"],
                "plazo": solicitud["plazo_meses"],
                "tea": solicitud["tea"],
                "destino": solicitud["destino"],
                "garantia": solicitud["garantia"],
                "seguro": solicitud["seguro_desgravamen"],
                "ingresos": solicitud.get("ingresos_mensuales"),
                "gastos": solicitud.get("gastos_mensuales"),
            },
        )
        if asesor is not None:
            self.ventas_repo.execute(
                """
                insert into cartera_diaria (asesor_id, cliente_id, tipo, prioridad, estado)
                values (:asesor_id, :cliente_id, 'NUEVA_SOLICITUD', 1, 'PENDIENTE')
                on conflict do nothing
                """,
                {"asesor_id": asesor["id"], "cliente_id": solicitud["cliente_id"]},
            )
        self.ventas_repo.create_sync_outbox("SOLICITUD_CREDITO_CREADA", "solicitudes_credito", solicitud["id"], solicitud)
