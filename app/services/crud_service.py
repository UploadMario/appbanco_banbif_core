from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.repositories.banking_repository import BankingRepository
from app.schemas.auth import AuthenticatedUser
from app.schemas.banking import ClienteCreate, ClienteUpdate, EstadoClienteUpdate


class CrudService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = BankingRepository(db)

    def listar_clientes(self, user: AuthenticatedUser) -> dict:
        if user.role.value == "ADMIN" or user.role.value == "SUPERVISOR":
            data = self.repo.many(
                """
                select c.*, u.nombre, u.email, u.activo as usuario_activo
                from clientes c
                join usuarios u on u.id = c.usuario_id
                order by c.created_at desc
                """
            )
            return {"success": True, "data": data}
        if not user.asesor_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No autorizado para listar clientes")
        data = self.repo.many(
            """
            select distinct c.*, u.nombre, u.email, u.activo as usuario_activo
            from cartera_diaria cd
            join clientes c on c.id = cd.cliente_id
            join usuarios u on u.id = c.usuario_id
            where cd.asesor_id = :asesor_id
            order by c.created_at desc
            """,
            {"asesor_id": user.asesor_id},
        )
        return {"success": True, "data": data}

    def obtener_cliente(self, user: AuthenticatedUser, cliente_id: str) -> dict:
        self._assert_cliente_visible(user, cliente_id)
        data = self.repo.one(
            """
            select c.*, u.nombre, u.email, u.activo as usuario_activo
            from clientes c
            join usuarios u on u.id = c.usuario_id
            where c.id = :id
            """,
            {"id": cliente_id},
        )
        if data is None:
            raise HTTPException(status_code=404, detail="Cliente no encontrado")
        return {"success": True, "data": data}

    def crear_cliente(self, user: AuthenticatedUser, payload: ClienteCreate) -> dict:
        if user.role.value not in {"ASESOR", "SUPERVISOR", "ADMIN"}:
            raise HTTPException(status_code=403, detail="No autorizado para crear clientes")
        exists = self.repo.one("select id from clientes where documento = :documento", {"documento": payload.documento})
        if exists:
            raise HTTPException(status_code=409, detail="Ya existe un cliente con ese documento")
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
        if user.asesor_id:
            self.repo.execute(
                """
                insert into cartera_diaria (asesor_id, cliente_id, tipo, prioridad, estado)
                values (:asesor_id, :cliente_id, 'NUEVA_SOLICITUD', 2, 'PENDIENTE')
                on conflict do nothing
                """,
                {"asesor_id": user.asesor_id, "cliente_id": cliente["id"]},
            )
        self.db.commit()
        return {"success": True, "data": cliente}

    def actualizar_cliente(self, user: AuthenticatedUser, cliente_id: str, payload: ClienteUpdate) -> dict:
        self._assert_cliente_visible(user, cliente_id, requiere_admin=False)
        updates = payload.model_dump(exclude_none=True)
        if "nombre" in updates:
            self.repo.execute(
                "update usuarios set nombre = :nombre, updated_at = now() where id = (select usuario_id from clientes where id = :id)",
                {"id": cliente_id, "nombre": updates.pop("nombre")},
            )
        allowed = {key: value for key, value in updates.items() if key in {"telefono", "correo", "direccion", "negocio_nombre"}}
        if allowed:
            set_clause = ", ".join(f"{key} = :{key}" for key in allowed)
            self.repo.execute(
                f"update clientes set {set_clause}, updated_at = now() where id = :id",
                {**allowed, "id": cliente_id},
            )
        self.db.commit()
        return self.obtener_cliente(user, cliente_id)

    def cambiar_estado_cliente(self, user: AuthenticatedUser, cliente_id: str, payload: EstadoClienteUpdate) -> dict:
        if user.role.value not in {"SUPERVISOR", "ADMIN"}:
            raise HTTPException(status_code=403, detail="Solo supervisor/admin puede cambiar estado de cliente")
        data = self.repo.one(
            """
            update clientes
            set activo = :activo, updated_at = now()
            where id = :id
            returning *
            """,
            {"id": cliente_id, "activo": payload.activo, "motivo": payload.motivo},
        )
        if data is None:
            raise HTTPException(status_code=404, detail="Cliente no encontrado")
        self.db.commit()
        data["motivo"] = payload.motivo
        return {"success": True, "data": data}

    def _assert_cliente_visible(self, user: AuthenticatedUser, cliente_id: str, requiere_admin: bool = False) -> None:
        if user.role.value in {"ADMIN", "SUPERVISOR"}:
            return
        if requiere_admin:
            raise HTTPException(status_code=403, detail="Acceso restringido")
        if user.asesor_id:
            assigned = self.repo.one(
                "select id from cartera_diaria where cliente_id = :cliente_id and asesor_id = :asesor_id limit 1",
                {"cliente_id": cliente_id, "asesor_id": user.asesor_id},
            )
            if assigned:
                return
        raise HTTPException(status_code=403, detail="Cliente no asignado")
