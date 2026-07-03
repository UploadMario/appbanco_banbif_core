from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import require_roles
from app.core.permissions import Role
from app.db.session import get_ventas_db
from app.schemas.auth import AuthenticatedUser
from app.schemas.banking import (
    BuroCreate,
    ClienteCreate,
    DocumentoCreate,
    FirmaCreate,
    GestionCobranzaCreate,
    PreEvaluacionCreate,
    SolicitudUpdate,
    SolicitudVentasCreate,
    VisitaCreate,
)
from app.services.crud_service import CrudService
from app.services.ventas_service import VentasService

router = APIRouter(prefix="/ventas", tags=["ventas"])


@router.get("/dashboard")
def dashboard(user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).dashboard(user)


@router.get("/cartera")
def cartera(user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).cartera(user)


@router.get("/cartera/{cartera_id}")
def cartera_detalle(cartera_id: str, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).cartera_detalle(user, cartera_id)


@router.post("/cartera/{cartera_id}/visita")
def registrar_visita(
    cartera_id: str,
    payload: VisitaCreate,
    user: AuthenticatedUser = Depends(require_roles(Role.asesor)),
    db: Session = Depends(get_ventas_db),
) -> dict:
    return VentasService(db).registrar_visita(user, cartera_id, payload)


@router.get("/clientes")
def clientes(user: AuthenticatedUser = Depends(require_roles(Role.asesor, Role.supervisor, Role.admin)), db: Session = Depends(get_ventas_db)) -> dict:
    return CrudService(db).listar_clientes(user)


@router.get("/clientes/{cliente_id}/ficha")
def ficha_cliente(cliente_id: str, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).ficha_cliente(user, cliente_id)


@router.get("/clientes/{cliente_id}")
def ficha_cliente_alias(cliente_id: str, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).ficha_cliente(user, cliente_id)


@router.post("/clientes")
def crear_cliente(payload: ClienteCreate, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).crear_cliente(user, payload)


@router.post("/solicitudes-credito")
def crear_solicitud(payload: SolicitudVentasCreate, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).crear_solicitud(user, payload)


@router.get("/solicitudes-credito")
def solicitudes(user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).solicitudes(user)


@router.get("/solicitudes")
def solicitudes_alias(user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).solicitudes(user)


@router.get("/solicitudes-credito/{solicitud_id}")
def solicitud_detalle(solicitud_id: str, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).solicitud_detalle(user, solicitud_id)


@router.put("/solicitudes-credito/{solicitud_id}")
def actualizar_solicitud(
    solicitud_id: str,
    payload: SolicitudUpdate,
    user: AuthenticatedUser = Depends(require_roles(Role.asesor)),
    db: Session = Depends(get_ventas_db),
) -> dict:
    return VentasService(db).actualizar_solicitud(user, solicitud_id, payload)


@router.post("/solicitudes-credito/{solicitud_id}/pre-evaluacion")
def pre_evaluacion(
    solicitud_id: str,
    payload: PreEvaluacionCreate,
    user: AuthenticatedUser = Depends(require_roles(Role.asesor)),
    db: Session = Depends(get_ventas_db),
) -> dict:
    return VentasService(db).pre_evaluacion(user, solicitud_id, payload)


@router.post("/pre-evaluacion/{solicitud_id}")
def pre_evaluacion_alias(
    solicitud_id: str,
    payload: PreEvaluacionCreate,
    user: AuthenticatedUser = Depends(require_roles(Role.asesor)),
    db: Session = Depends(get_ventas_db),
) -> dict:
    return VentasService(db).pre_evaluacion(user, solicitud_id, payload)


@router.post("/solicitudes-credito/{solicitud_id}/buro")
def buro(solicitud_id: str, payload: BuroCreate, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).buro(user, solicitud_id, payload)


@router.post("/buro/{solicitud_id}")
def buro_alias(solicitud_id: str, payload: BuroCreate, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).buro(user, solicitud_id, payload)


@router.post("/solicitudes-credito/{solicitud_id}/documentos")
def documento(
    solicitud_id: str,
    payload: DocumentoCreate,
    user: AuthenticatedUser = Depends(require_roles(Role.asesor)),
    db: Session = Depends(get_ventas_db),
) -> dict:
    return VentasService(db).documento(user, solicitud_id, payload)


@router.post("/documentos/{solicitud_id}")
def documento_alias(
    solicitud_id: str,
    payload: DocumentoCreate,
    user: AuthenticatedUser = Depends(require_roles(Role.asesor)),
    db: Session = Depends(get_ventas_db),
) -> dict:
    return VentasService(db).documento(user, solicitud_id, payload)


@router.post("/solicitudes-credito/{solicitud_id}/firma")
def firma(solicitud_id: str, payload: FirmaCreate, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).firma(user, solicitud_id, payload)


@router.post("/firma/{solicitud_id}")
def firma_alias(solicitud_id: str, payload: FirmaCreate, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).firma(user, solicitud_id, payload)


@router.post("/solicitudes-credito/{solicitud_id}/enviar-comite")
def enviar_comite(solicitud_id: str, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).enviar_comite(user, solicitud_id)


@router.post("/expedientes/{solicitud_id}/enviar-comite")
def enviar_comite_alias(solicitud_id: str, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).enviar_comite(user, solicitud_id)


@router.get("/reportes")
def reportes(user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).reportes(user)


@router.get("/cobranza")
def cobranza(user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).cobranza(user)


@router.post("/cobranza/gestion")
def registrar_gestion_cobranza(payload: GestionCobranzaCreate, user: AuthenticatedUser = Depends(require_roles(Role.asesor)), db: Session = Depends(get_ventas_db)) -> dict:
    return VentasService(db).registrar_gestion_cobranza(user, payload)
