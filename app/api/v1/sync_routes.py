from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import require_roles
from app.core.permissions import Role
from app.db.session import get_ventas_db
from app.schemas.auth import AuthenticatedUser
from app.services.sync_service import SyncService

router = APIRouter(prefix="/sync", tags=["sync"])


@router.get("/outbox")
def outbox(_: AuthenticatedUser = Depends(require_roles(Role.supervisor, Role.admin)), db: Session = Depends(get_ventas_db)) -> dict:
    return SyncService(db).outbox()


@router.post("/promover")
def promover(_: AuthenticatedUser = Depends(require_roles(Role.admin)), db: Session = Depends(get_ventas_db)) -> dict:
    return SyncService(db).promover()


@router.get("/logs")
def logs(_: AuthenticatedUser = Depends(require_roles(Role.supervisor, Role.admin)), db: Session = Depends(get_ventas_db)) -> dict:
    return SyncService(db).logs()
