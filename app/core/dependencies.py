from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from app.core.permissions import Role, has_permission
from app.core.security import decode_access_token
from app.schemas.auth import AuthenticatedUser

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_current_user(token: Annotated[str, Depends(oauth2_scheme)]) -> AuthenticatedUser:
    try:
        payload = decode_access_token(token)
        return AuthenticatedUser(
            user_id=str(payload["sub"]),
            role=Role(payload["role"]),
            display_name=str(payload.get("name") or payload["sub"]),
            documento=payload.get("documento"),
            codigo_empleado=payload.get("codigo_empleado"),
            email=payload.get("email"),
            cliente_id=payload.get("cliente_id"),
            asesor_id=payload.get("asesor_id"),
            db_scope=payload.get("db_scope"),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token invalido, ausente o expirado",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def require_permission(permission: str):
    def dependency(user: Annotated[AuthenticatedUser, Depends(get_current_user)]) -> AuthenticatedUser:
        if not has_permission(user.role, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="El rol no tiene permiso para esta operacion",
            )
        return user

    return dependency


def require_roles(*roles: Role):
    def dependency(user: Annotated[AuthenticatedUser, Depends(get_current_user)]) -> AuthenticatedUser:
        if user.role == Role.superadmin:
            return user
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="El rol no tiene permiso para esta operacion",
            )
        return user

    return dependency


def require_cliente_owner(user: AuthenticatedUser, cliente_id: str) -> None:
    if user.role in {Role.admin, Role.superadmin, Role.supervisor}:
        return
    if user.role != Role.cliente or user.cliente_id != cliente_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No puede acceder a datos de otro cliente")


def require_asesor_owner(user: AuthenticatedUser, asesor_id: str) -> None:
    if user.role in {Role.admin, Role.superadmin, Role.supervisor}:
        return
    if user.role != Role.asesor or user.asesor_id != asesor_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No puede acceder a cartera de otro asesor")
