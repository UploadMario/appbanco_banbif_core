from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.permissions import Role
from app.core.security import create_access_token, verify_password
from app.repositories.auth_repository import AuthRepository
from app.schemas.auth import AuthenticatedUser, LoginRequest, TokenResponse


class AuthService:
    def __init__(self, clientes_db: Session, ventas_db: Session | None = None):
        self.clientes_db = clientes_db
        self.ventas_db = ventas_db or clientes_db

    def login(self, payload: LoginRequest) -> TokenResponse:
        identifier = payload.identifier.strip()
        user, repository, db_scope = self._find_user(identifier)
        if user is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Credenciales invalidas")

        if not user["activo"]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Usuario inactivo")

        locked_until = user.get("locked_until")
        if locked_until is not None and locked_until > datetime.now(UTC):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Usuario bloqueado hasta {locked_until.isoformat()}",
            )

        if not verify_password(payload.password, user["password_hash"]):
            repository.register_failed_login(user["id"])
            repository.db.commit()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Credenciales invalidas")

        repository.register_successful_login(user["id"])
        repository.db.commit()

        auth_user = AuthenticatedUser(
            user_id=user["id"],
            role=Role(user["role"]),
            display_name=user["nombre"],
            documento=user.get("documento"),
            codigo_empleado=user.get("codigo_empleado"),
            email=user.get("email"),
            cliente_id=user.get("cliente_id"),
            asesor_id=user.get("asesor_id"),
            db_scope=db_scope,
        )
        token = create_access_token(
            subject=auth_user.user_id,
            role=str(auth_user.role),
            extra_claims={
                "name": auth_user.display_name,
                "documento": auth_user.documento,
                "codigo_empleado": auth_user.codigo_empleado,
                "email": auth_user.email,
                "cliente_id": auth_user.cliente_id,
                "asesor_id": auth_user.asesor_id,
                "db_scope": db_scope,
            },
        )
        return TokenResponse(access_token=token, user=auth_user)

    def _find_user(self, identifier: str) -> tuple[dict | None, AuthRepository, str]:
        clientes_repository = AuthRepository(self.clientes_db)
        cliente_user = clientes_repository.find_user_for_login(identifier)

        ventas_repository = AuthRepository(self.ventas_db)
        ventas_user = ventas_repository.find_user_for_login(identifier)

        if ventas_user is not None and ventas_user.get("role") in {"ASESOR", "SUPERVISOR", "ADMIN", "SUPERADMIN", "AUDITOR"}:
            return ventas_user, ventas_repository, "VENTAS"
        if cliente_user is not None and cliente_user.get("role") == "CLIENTE":
            return cliente_user, clientes_repository, "CLIENTES"
        if ventas_user is not None:
            return ventas_user, ventas_repository, "VENTAS"
        if cliente_user is not None:
            return cliente_user, clientes_repository, "CLIENTES"

        return None, ventas_repository, "VENTAS"
