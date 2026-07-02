import json
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.repositories.base import row_to_dict, rows_to_list


class BankingRepository:
    def __init__(self, db: Session):
        self.db = db

    def one(self, sql: str, params: dict | None = None) -> dict | None:
        row = self.db.execute(text(sql), params or {}).mappings().first()
        return row_to_dict(row)

    def many(self, sql: str, params: dict | None = None) -> list[dict]:
        rows = self.db.execute(text(sql), params or {}).mappings().all()
        return rows_to_list(rows)

    def execute(self, sql: str, params: dict | None = None) -> None:
        self.db.execute(text(sql), params or {})

    def cliente_by_user(self, user_id: str) -> dict | None:
        return self.one(
            """
            select c.*, u.nombre, u.email as usuario_email
            from clientes c
            join usuarios u on u.id = c.usuario_id
            where c.usuario_id = :user_id and c.activo = true
            """,
            {"user_id": user_id},
        )

    def asesor_by_user(self, user_id: str) -> dict | None:
        return self.one(
            """
            select a.*, u.nombre, u.email as usuario_email
            from asesores a
            join usuarios u on u.id = a.usuario_id
            where a.usuario_id = :user_id and a.activo = true
            """,
            {"user_id": user_id},
        )

    def product_by_code(self, code: str) -> dict | None:
        return self.one("select * from productos_credito where codigo = :code and activo = true", {"code": code})

    def create_sync_outbox(self, event_type: str, entity: str, entity_id: str, payload: dict) -> None:
        self.execute(
            """
            insert into sync_outbox (tipo_evento, entidad, entidad_id, payload_json)
            values (:event_type, :entity, :entity_id, cast(:payload as jsonb))
            """,
            {"event_type": event_type, "entity": entity, "entity_id": entity_id, "payload": json.dumps(payload, default=str)},
        )

    def create_notification(self, cliente_id: str, title: str, message: str) -> None:
        self.execute(
            """
            insert into notificaciones (cliente_id, titulo, mensaje)
            values (:cliente_id, :title, :message)
            """,
            {"cliente_id": cliente_id, "title": title, "message": message},
        )

    def next_expediente(self) -> str:
        return f"EXP-{uuid4().hex[:10].upper()}"
