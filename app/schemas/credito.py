from pydantic import BaseModel, Field


class SimulacionCreditoRequest(BaseModel):
    monto: float = Field(gt=0, examples=[10000])
    plazo_meses: int = Field(ge=1, le=60, examples=[12])
    tea: float = Field(gt=0, le=1, examples=[0.24])


class CronogramaItem(BaseModel):
    numero_cuota: int
    capital: float
    interes: float
    cuota: float
    saldo: float


class SimulacionCreditoResponse(BaseModel):
    monto: float
    plazo_meses: int
    tea: float
    tem: float
    cuota: float
    total_intereses: float
    total_pagar: float
    cronograma: list[CronogramaItem]
