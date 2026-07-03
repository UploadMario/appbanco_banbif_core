from pydantic import BaseModel, Field, model_validator


SIMULATION_REFERENCE_WARNING = (
    "La simulación es referencial. La tasa final, cuota y condiciones están "
    "sujetas a evaluación crediticia, perfil del cliente, monto solicitado, "
    "plazo elegido y políticas vigentes del banco."
)


class SimulacionCreditoRequest(BaseModel):
    monto: float = Field(gt=0, examples=[10000])
    plazo_meses: int = Field(ge=1, le=60, examples=[12])
    tea: float | None = Field(default=None, gt=0, le=1, examples=[0.24])
    tcea: float | None = Field(default=None, gt=0, le=1, examples=[0.2136])
    producto_codigo: str | None = Field(default=None, max_length=40, examples=["PRESTAMO_PERSONAL"])

    @model_validator(mode="after")
    def requiere_tasa(self) -> "SimulacionCreditoRequest":
        if self.tea is None and self.tcea is None:
            raise ValueError("Debe enviar TEA o TCEA referencial para simular")
        return self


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
    tcea: float | None = None
    tasa_anual_usada: float
    tipo_tasa: str
    tem: float
    tcem: float
    cuota: float
    total_intereses: float
    total_pagar: float
    advertencia: str = SIMULATION_REFERENCE_WARNING
    cronograma: list[CronogramaItem]
