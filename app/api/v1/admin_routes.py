from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import require_roles
from app.core.permissions import Role
from app.db.session import get_clientes_db, get_ventas_db
from app.schemas.auth import AuthenticatedUser
from app.schemas.banking import CondicionRequest, ObservacionRequest, ProductoFinancieroUpdate, RechazoRequest, UsuarioCreate, UsuarioUpdate
from app.services.admin_service import AdminService

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/dashboard")
def dashboard(_: AuthenticatedUser = Depends(require_roles(Role.supervisor, Role.admin)), db: Session = Depends(get_ventas_db)) -> dict:
    return AdminService(db).dashboard()


@router.get("/solicitudes")
def solicitudes(_: AuthenticatedUser = Depends(require_roles(Role.supervisor, Role.admin)), db: Session = Depends(get_ventas_db)) -> dict:
    return AdminService(db).solicitudes()


@router.get("/solicitudes/{solicitud_id}")
def solicitud_detalle(solicitud_id: str, _: AuthenticatedUser = Depends(require_roles(Role.supervisor, Role.admin)), db: Session = Depends(get_ventas_db)) -> dict:
    return AdminService(db).solicitud_detalle(solicitud_id)


@router.post("/solicitudes/{solicitud_id}/observar")
def observar(
    solicitud_id: str,
    payload: ObservacionRequest,
    user: AuthenticatedUser = Depends(require_roles(Role.supervisor, Role.admin)),
    db: Session = Depends(get_ventas_db),
    clientes_db: Session = Depends(get_clientes_db),
) -> dict:
    return AdminService(db, clientes_db).observar(solicitud_id, payload, user)


@router.put("/solicitudes/{solicitud_id}/aprobar")
def aprobar(
    solicitud_id: str,
    user: AuthenticatedUser = Depends(require_roles(Role.supervisor, Role.admin)),
    db: Session = Depends(get_ventas_db),
    clientes_db: Session = Depends(get_clientes_db),
) -> dict:
    return AdminService(db, clientes_db).aprobar(solicitud_id, user)


@router.post("/solicitudes/{solicitud_id}/aprobar")
def aprobar_post(
    solicitud_id: str,
    user: AuthenticatedUser = Depends(require_roles(Role.supervisor, Role.admin)),
    db: Session = Depends(get_ventas_db),
    clientes_db: Session = Depends(get_clientes_db),
) -> dict:
    return AdminService(db, clientes_db).aprobar(solicitud_id, user)


@router.put("/solicitudes/{solicitud_id}/rechazar")
def rechazar(
    solicitud_id: str,
    payload: RechazoRequest,
    user: AuthenticatedUser = Depends(require_roles(Role.supervisor, Role.admin)),
    db: Session = Depends(get_ventas_db),
    clientes_db: Session = Depends(get_clientes_db),
) -> dict:
    return AdminService(db, clientes_db).rechazar(solicitud_id, payload, user)


@router.post("/solicitudes/{solicitud_id}/rechazar")
def rechazar_post(
    solicitud_id: str,
    payload: RechazoRequest,
    user: AuthenticatedUser = Depends(require_roles(Role.supervisor, Role.admin)),
    db: Session = Depends(get_ventas_db),
    clientes_db: Session = Depends(get_clientes_db),
) -> dict:
    return AdminService(db, clientes_db).rechazar(solicitud_id, payload, user)


@router.put("/solicitudes/{solicitud_id}/condicionar")
def condicionar(
    solicitud_id: str,
    payload: CondicionRequest,
    user: AuthenticatedUser = Depends(require_roles(Role.supervisor, Role.admin)),
    db: Session = Depends(get_ventas_db),
    clientes_db: Session = Depends(get_clientes_db),
) -> dict:
    return AdminService(db, clientes_db).condicionar(solicitud_id, payload, user)


@router.post("/solicitudes/{solicitud_id}/condicionar")
def condicionar_post(
    solicitud_id: str,
    payload: CondicionRequest,
    user: AuthenticatedUser = Depends(require_roles(Role.supervisor, Role.admin)),
    db: Session = Depends(get_ventas_db),
    clientes_db: Session = Depends(get_clientes_db),
) -> dict:
    return AdminService(db, clientes_db).condicionar(solicitud_id, payload, user)


@router.post("/solicitudes/{solicitud_id}/desembolsar")
def desembolsar(
    solicitud_id: str,
    user: AuthenticatedUser = Depends(require_roles(Role.supervisor, Role.admin)),
    db: Session = Depends(get_ventas_db),
    clientes_db: Session = Depends(get_clientes_db),
) -> dict:
    return AdminService(db, clientes_db).desembolsar(solicitud_id, user)


@router.get("/reportes")
def reportes(_: AuthenticatedUser = Depends(require_roles(Role.supervisor, Role.admin)), db: Session = Depends(get_ventas_db)) -> dict:
    return AdminService(db).reportes()


@router.get("/usuarios")
def usuarios(_: AuthenticatedUser = Depends(require_roles(Role.admin)), db: Session = Depends(get_ventas_db)) -> dict:
    return AdminService(db).usuarios()


@router.get("/productos")
def productos(_: AuthenticatedUser = Depends(require_roles(Role.admin)), db: Session = Depends(get_ventas_db)) -> dict:
    return AdminService(db).productos_financieros()


@router.patch("/productos/{codigo}/parametros")
def actualizar_producto(
    codigo: str,
    payload: ProductoFinancieroUpdate,
    user: AuthenticatedUser = Depends(require_roles(Role.admin)),
    db: Session = Depends(get_ventas_db),
) -> dict:
    return AdminService(db).actualizar_producto_financiero(codigo, payload, user)


@router.post("/usuarios")
def crear_usuario(payload: UsuarioCreate, _: AuthenticatedUser = Depends(require_roles(Role.admin)), db: Session = Depends(get_ventas_db)) -> dict:
    return AdminService(db).crear_usuario(payload)


@router.put("/usuarios/{usuario_id}")
def actualizar_usuario(
    usuario_id: str,
    payload: UsuarioUpdate,
    _: AuthenticatedUser = Depends(require_roles(Role.admin)),
    db: Session = Depends(get_ventas_db),
) -> dict:
    return AdminService(db).actualizar_usuario(usuario_id, payload)


@router.delete("/usuarios/{usuario_id}")
def eliminar_usuario(usuario_id: str, _: AuthenticatedUser = Depends(require_roles(Role.admin)), db: Session = Depends(get_ventas_db)) -> dict:
    return AdminService(db).desactivar_usuario(usuario_id)
