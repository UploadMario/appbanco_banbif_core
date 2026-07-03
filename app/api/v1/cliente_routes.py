from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import require_roles
from app.core.permissions import Role
from app.db.session import get_clientes_db, get_ventas_db
from app.schemas.auth import AuthenticatedUser
from app.schemas.banking import PagoCreditoCreate, SolicitudClienteCreate
from app.services.cliente_service import ClienteService

router = APIRouter(prefix="/clientes", tags=["clientes"])


@router.get("/me/perfil")
def perfil(user: AuthenticatedUser = Depends(require_roles(Role.cliente)), db: Session = Depends(get_clientes_db)) -> dict:
    return ClienteService(db).perfil(user)


@router.get("/me/dashboard")
def dashboard(user: AuthenticatedUser = Depends(require_roles(Role.cliente)), db: Session = Depends(get_clientes_db)) -> dict:
    return ClienteService(db).dashboard(user)


@router.get("/me/cuentas")
def cuentas(user: AuthenticatedUser = Depends(require_roles(Role.cliente)), db: Session = Depends(get_clientes_db)) -> dict:
    return ClienteService(db).cuentas(user)


@router.get("/me/tarjetas")
def tarjetas(user: AuthenticatedUser = Depends(require_roles(Role.cliente)), db: Session = Depends(get_clientes_db)) -> dict:
    return ClienteService(db).tarjetas(user)


@router.get("/me/creditos")
def creditos(user: AuthenticatedUser = Depends(require_roles(Role.cliente)), db: Session = Depends(get_clientes_db)) -> dict:
    return ClienteService(db).creditos(user)


@router.get("/me/creditos/{credito_id}/cronograma")
def cronograma(credito_id: str, user: AuthenticatedUser = Depends(require_roles(Role.cliente)), db: Session = Depends(get_clientes_db)) -> dict:
    return ClienteService(db).cronograma(user, credito_id)


@router.post("/me/pagos-credito")
def pagar_credito(
    payload: PagoCreditoCreate,
    user: AuthenticatedUser = Depends(require_roles(Role.cliente)),
    db: Session = Depends(get_clientes_db),
) -> dict:
    return ClienteService(db).pagar_credito(user, payload)


@router.get("/me/movimientos")
def movimientos(user: AuthenticatedUser = Depends(require_roles(Role.cliente)), db: Session = Depends(get_clientes_db)) -> dict:
    return ClienteService(db).movimientos(user)


@router.get("/me/notificaciones")
def notificaciones(user: AuthenticatedUser = Depends(require_roles(Role.cliente)), db: Session = Depends(get_clientes_db)) -> dict:
    return ClienteService(db).notificaciones(user)


@router.get("/me/solicitudes-credito")
def solicitudes(user: AuthenticatedUser = Depends(require_roles(Role.cliente)), db: Session = Depends(get_clientes_db)) -> dict:
    return ClienteService(db).solicitudes(user)


@router.post("/me/solicitudes-credito")
def crear_solicitud(
    payload: SolicitudClienteCreate,
    user: AuthenticatedUser = Depends(require_roles(Role.cliente)),
    db: Session = Depends(get_clientes_db),
    ventas_db: Session = Depends(get_ventas_db),
) -> dict:
    return ClienteService(db, ventas_db).crear_solicitud(user, payload)
