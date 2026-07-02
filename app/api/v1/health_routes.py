from fastapi import APIRouter
from sqlalchemy import text

from app.core.config import settings
from app.db.session import ClientesEngine, VentasEngine

router = APIRouter(tags=["health"])


@router.get("/health")
def root_health() -> dict:
    return health()


@router.get("/api/v1/health")
def health() -> dict:
    clientes_ok = _check_engine(ClientesEngine)
    ventas_ok = _check_engine(VentasEngine)
    return {
        "status": "ok",
        "service": settings.app_name,
        "environment": settings.environment,
        "clientes_database_configured": bool(settings.effective_clientes_database_url),
        "clientes_database_ok": clientes_ok,
        "ventas_database_configured": bool(settings.effective_ventas_database_url),
        "ventas_database_ok": ventas_ok,
        "database_configured": bool(settings.effective_clientes_database_url and settings.effective_ventas_database_url),
        "database_ok": clientes_ok and ventas_ok,
    }


def _check_engine(engine) -> bool:
    if engine is not None:
        try:
            with engine.connect() as conn:
                conn.execute(text("select 1"))
            return True
        except Exception:
            return False
    return False
