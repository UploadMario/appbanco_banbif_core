from sqlalchemy import text
from sqlalchemy.orm import Session

from app.repositories.base import row_to_dict


class AuthRepository:
    def __init__(self, db: Session):
        self.db = db

    def find_user_for_login(self, identifier: str) -> dict | None:
        row = self.db.execute(
            text(
                """
                select
                  u.id,
                  u.documento,
                  u.codigo_empleado,
                  u.email,
                  u.nombre,
                  u.password_hash,
                  u.activo,
                  u.failed_login_attempts,
                  u.locked_until,
                  r.codigo as role,
                  c.id as cliente_id,
                  a.id as asesor_id
                from usuarios u
                join roles r on r.id = u.rol_id
                left join clientes c on c.usuario_id = u.id and c.activo = true
                left join asesores a on a.usuario_id = u.id and a.activo = true
                where lower(coalesce(u.documento, '')) = lower(:identifier)
                   or lower(coalesce(u.codigo_empleado, '')) = lower(:identifier)
                   or lower(coalesce(u.email, '')) = lower(:identifier)
                limit 1
                """
            ),
            {"identifier": identifier},
        ).mappings().first()
        return row_to_dict(row)

    def register_failed_login(self, user_id: str, max_attempts: int = 5) -> None:
        self.db.execute(
            text(
                """
                update usuarios
                set failed_login_attempts = failed_login_attempts + 1,
                    locked_until = case
                      when failed_login_attempts + 1 >= :max_attempts then now() + interval '30 minutes'
                      else locked_until
                    end,
                    updated_at = now()
                where id = :user_id
                """
            ),
            {"user_id": user_id, "max_attempts": max_attempts},
        )

    def register_successful_login(self, user_id: str) -> None:
        self.db.execute(
            text(
                """
                update usuarios
                set failed_login_attempts = 0,
                    locked_until = null,
                    last_login_at = now(),
                    updated_at = now()
                where id = :user_id
                """
            ),
            {"user_id": user_id},
        )
