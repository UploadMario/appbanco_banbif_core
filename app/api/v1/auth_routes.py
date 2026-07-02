from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.session import get_clientes_db, get_ventas_db
from app.schemas.auth import AuthenticatedUser, LoginRequest, TokenResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    clientes_db: Session = Depends(get_clientes_db),
    ventas_db: Session = Depends(get_ventas_db),
) -> TokenResponse:
    return AuthService(clientes_db, ventas_db).login(payload)


@router.get("/me", response_model=AuthenticatedUser)
def me(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    return user
