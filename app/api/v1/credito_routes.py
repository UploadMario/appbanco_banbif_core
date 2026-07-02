from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.permissions import Role
from app.db.session import get_clientes_db, get_ventas_db
from app.repositories.banking_repository import BankingRepository
from app.schemas.auth import AuthenticatedUser
from app.schemas.credito import SimulacionCreditoRequest, SimulacionCreditoResponse
from app.services.credito_service import simular_credito

router = APIRouter(prefix="/creditos", tags=["creditos"])


@router.post("/simular", response_model=SimulacionCreditoResponse)
def simular(payload: SimulacionCreditoRequest) -> SimulacionCreditoResponse:
    return simular_credito(payload)


@router.post("/evaluar")
def evaluar(payload: SimulacionCreditoRequest, _: AuthenticatedUser = Depends(get_current_user)) -> dict:
    simulacion = simular_credito(payload)
    capacidad_minima = simulacion.cuota / 0.35
    return {
        "success": True,
        "data": {
            "resultado": "APTO",
            "cuota": simulacion.cuota,
            "ingreso_minimo_referencial": round(capacidad_minima, 2),
            "mensaje": "Evaluacion referencial aprobada. La decision final depende de buro y comite.",
        },
    }


@router.get("/{credito_id}")
def credito(
    credito_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    clientes_db: Session = Depends(get_clientes_db),
    ventas_db: Session = Depends(get_ventas_db),
) -> dict:
    db = clientes_db if user.role == Role.cliente else ventas_db
    repo = BankingRepository(db)
    if user.role == Role.cliente:
        data = repo.one("select * from creditos where id = :id and cliente_id = :cliente_id", {"id": credito_id, "cliente_id": user.cliente_id})
    else:
        data = repo.one("select * from creditos where id = :id", {"id": credito_id})
    if data is None:
        raise HTTPException(status_code=404, detail="Credito no encontrado")
    return {"success": True, "data": data}


@router.get("/{credito_id}/cronograma")
def cronograma(
    credito_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    clientes_db: Session = Depends(get_clientes_db),
    ventas_db: Session = Depends(get_ventas_db),
) -> dict:
    db = clientes_db if user.role == Role.cliente else ventas_db
    repo = BankingRepository(db)
    if user.role == Role.cliente:
        credito_data = repo.one("select id from creditos where id = :id and cliente_id = :cliente_id", {"id": credito_id, "cliente_id": user.cliente_id})
    else:
        credito_data = repo.one("select id from creditos where id = :id", {"id": credito_id})
    if credito_data is None:
        raise HTTPException(status_code=404, detail="Credito no encontrado")
    data = repo.many("select * from cronograma_credito where credito_id = :id order by numero_cuota", {"id": credito_id})
    return {"success": True, "data": data}
