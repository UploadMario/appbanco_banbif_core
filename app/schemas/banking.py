from pydantic import BaseModel, Field


class SolicitudClienteCreate(BaseModel):
    monto: float = Field(gt=0)
    plazo_meses: int = Field(ge=1, le=60)
    destino: str = Field(min_length=3, max_length=300)
    garantia: str | None = Field(default=None, max_length=300)
    seguro_desgravamen: bool = True
    producto_codigo: str = "MICRO_CAPITAL"
    tea: float = Field(default=0.4092, gt=0, le=1)
    negocio_nombre: str | None = Field(default=None, max_length=160)
    ingresos_mensuales: float | None = Field(default=None, ge=0)
    gastos_mensuales: float | None = Field(default=None, ge=0)


class VisitaCreate(BaseModel):
    resultado: str = Field(min_length=2, max_length=60)
    observacion: str = Field(min_length=5, max_length=600)
    latitud: float = Field(ge=-90, le=90)
    longitud: float = Field(ge=-180, le=180)


class ClienteCreate(BaseModel):
    documento: str = Field(min_length=8, max_length=20)
    nombre: str = Field(min_length=3, max_length=120)
    telefono: str | None = Field(default=None, max_length=30)
    correo: str | None = Field(default=None, max_length=150)
    direccion: str | None = None
    negocio_nombre: str | None = Field(default=None, max_length=160)


class SolicitudVentasCreate(SolicitudClienteCreate):
    cliente_id: str


class SolicitudUpdate(BaseModel):
    monto: float | None = Field(default=None, gt=0)
    plazo_meses: int | None = Field(default=None, ge=1, le=60)
    destino: str | None = Field(default=None, min_length=3, max_length=300)
    garantia: str | None = Field(default=None, max_length=300)
    seguro_desgravamen: bool | None = None
    tea: float | None = Field(default=None, gt=0, le=1)


class PreEvaluacionCreate(BaseModel):
    ingresos_mensuales: float = Field(gt=0)
    gastos_mensuales: float = Field(default=0, ge=0)
    cuota_estimada: float = Field(gt=0)
    observacion: str | None = Field(default=None, max_length=600)


class BuroCreate(BaseModel):
    calificacion: str = Field(pattern="^(NORMAL|CPP|DEFICIENTE|DUDOSO|PERDIDA)$")
    entidades_deuda: int = Field(default=0, ge=0)
    deuda_total: float = Field(default=0, ge=0)
    dias_mora: int = Field(default=0, ge=0)
    en_lista_negra: bool = False


class DocumentoCreate(BaseModel):
    tipo: str = Field(min_length=3, max_length=60)
    storage_path: str | None = None
    metadata: dict = Field(default_factory=dict)


class FirmaCreate(BaseModel):
    storage_path: str | None = None
    consentimiento: bool = True


class RechazoRequest(BaseModel):
    motivo: str = Field(min_length=5, max_length=600)


class CondicionRequest(BaseModel):
    condicion: str = Field(min_length=5, max_length=600)
    monto_aprobado: float = Field(gt=0)


class UsuarioCreate(BaseModel):
    rol_codigo: str = Field(pattern="^(CLIENTE|ASESOR|SUPERVISOR|ADMIN)$")
    nombre: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    documento: str | None = Field(default=None, max_length=20)
    codigo_empleado: str | None = Field(default=None, max_length=20)
    email: str | None = Field(default=None, max_length=150)


class UsuarioUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=3, max_length=120)
    activo: bool | None = None
    reset_bloqueo: bool = False
