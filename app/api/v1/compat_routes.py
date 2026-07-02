from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, require_roles
from app.core.permissions import Role
from app.db.session import get_clientes_db, get_ventas_db
from app.schemas.auth import AuthenticatedUser
from app.schemas.banking import (
    BuroCreate,
    ClienteCreate,
    ClienteUpdate,
    CondicionRequest,
    EstadoClienteUpdate,
    PreEvaluacionCreate,
    RechazoRequest,
    SolicitudUpdate,
    SolicitudVentasCreate,
    VisitaCreate,
)
from app.services.admin_service import AdminService
from app.services.crud_service import CrudService
from app.services.ventas_service import VentasService

router = APIRouter(tags=["compatibilidad CRUD"])


@router.get("/clientes")
def listar_clientes(user: AuthenticatedUser = Depends(require_roles(Role.asesor, Role.supervisor, Role.admin)), db: Session = Depends(get_ventas_db)) -> dict:
    return CrudService(db).listar_clientes(user)


@router.post("/clientes")
def crear_cliente(payload: ClienteCreate, user: AuthenticatedUser = Depends(require_roles(Role.asesor, Role.supervisor, Role.admin)), db: Session = Depends(get_ventas_db)) -> dict:
    return CrudService(db).crear_cliente(user, payload)


@router.get("/clientes/{cliente_id}")
def obtener_cliente(cliente_id: str, user: AuthenticatedUser = Depends(require_roles(Role.asesor, Role.supervisor, Role.admin)), db: Session = Depends(get_ventas_db)) -> dict:
    return CrudService(db).obtener_cliente(user, cliente_id)


@router.patch("/clientes/{cliente_id}")
def actualizar_cliente(cliente_id: str, payload: ClienteUpdate, user: AuthenticatedUser = Depends(require_roles(Role.asesor, Role.supervisor, Role.admin)), db: Session = Depends(get_ventas_db)) -> dict:
    return CrudService(db).actualizar_cliente(user, cliente_id, payload)


@router.patch("/clientes/{cliente_id}/estado")
def cambiar_estado_cliente(cliente_id: str, payload: EstadoClienteUpdate, user: AuthenticatedUser = Depends(require_roles(Role.supervisor, Role.admin)), db: Session = Depends(get_ventas_db)) -> dict:
    return CrudService(db).cambiar_estado_cliente(user, cliente_id, payload)


@router.get("/cartera")
def cartera(user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).cartera(user)


@router.post("/cartera/{cartera_id}/visita")
def registrar_visita(cartera_id: str, payload: VisitaCreate, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).registrar_visita(user, cartera_id, payload)


@router.get("/solicitudes")
def solicitudes(user: AuthenticatedUser = Depends(get_current_user), db: Session = Depends(get_ventas_db)) -> dict:
    if user.role in {Role.supervisor, Role.admin}:
        return AdminService(db).solicitudes()
    if user.role == Role.asesor:
        return VentasService(db).solicitudes(user)
    return {"success": False, "data": [], "detail": "Usa /clientes/me/solicitudes-credito para rol CLIENTE"}


@router.post("/solicitudes")
def crear_solicitud(payload: SolicitudVentasCreate, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).crear_solicitud(user, payload)


@router.get("/solicitudes/{solicitud_id}")
def solicitud_detalle(solicitud_id: str, user: AuthenticatedUser = Depends(get_current_user), db: Session = Depends(get_ventas_db)) -> dict:
    if user.role in {Role.supervisor, Role.admin}:
        return AdminService(db).solicitud_detalle(solicitud_id)
    return VentasService(db).solicitud_detalle(user, solicitud_id)


@router.patch("/solicitudes/{solicitud_id}")
def actualizar_solicitud(solicitud_id: str, payload: SolicitudUpdate, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).actualizar_solicitud(user, solicitud_id, payload)


@router.post("/solicitudes/{solicitud_id}/enviar")
def enviar_solicitud(solicitud_id: str, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).enviar_comite(user, solicitud_id)


@router.post("/evaluacion/pre-evaluar/{solicitud_id}")
def pre_evaluar(solicitud_id: str, payload: PreEvaluacionCreate, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).pre_evaluacion(user, solicitud_id, payload)


@router.post("/buro/consultar/{solicitud_id}")
def consultar_buro(solicitud_id: str, payload: BuroCreate, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).buro(user, solicitud_id, payload)


@router.post("/comite/{solicitud_id}/decision")
def decision_comite(
    solicitud_id: str,
    decision: str,
    motivo: str | None = None,
    monto_aprobado: float | None = None,
    user: AuthenticatedUser = Depends(require_roles(Role.supervisor, Role.admin)),
    db: Session = Depends(get_ventas_db),
    clientes_db: Session = Depends(get_clientes_db),
) -> dict:
    service = AdminService(db, clientes_db)
    decision_upper = decision.upper()
    if decision_upper == "APROBADO":
        return service.aprobar(solicitud_id, user)
    if decision_upper == "RECHAZADO":
        return service.rechazar(solicitud_id, RechazoRequest(motivo=motivo or ""), user)
    if decision_upper == "CONDICIONADO":
        return service.condicionar(solicitud_id, CondicionRequest(condicion=motivo or "", monto_aprobado=monto_aprobado or 0), user)
    return {"success": False, "detail": "Decision invalida"}


@router.post("/desembolsos")
def desembolsar(solicitud_id: str, user: AuthenticatedUser = Depends(require_roles(Role.supervisor, Role.admin)), db: Session = Depends(get_ventas_db), clientes_db: Session = Depends(get_clientes_db)) -> dict:
    return AdminService(db, clientes_db).desembolsar(solicitud_id, user)


@router.get("/reportes/dashboard")
def dashboard(user: AuthenticatedUser = Depends(require_roles(Role.asesor, Role.supervisor, Role.admin)), db: Session = Depends(get_ventas_db)) -> dict:
    if user.role == Role.asesor:
        return VentasService(db).dashboard(user)
    return AdminService(db).dashboard()
