from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings


def _build_engine(database_url: str):
    if not database_url:
        return None
    return create_engine(
        database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 5, "prepare_threshold": None},
    )


ClientesEngine = _build_engine(settings.effective_clientes_database_url)
VentasEngine = _build_engine(settings.effective_ventas_database_url)
ClientesSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=ClientesEngine) if ClientesEngine else None
VentasSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=VentasEngine) if VentasEngine else None
SessionLocal = ClientesSessionLocal


def _yield_session(session_local, env_name: str) -> Generator[Session, None, None]:
    if session_local is None:
        raise RuntimeError(f"{env_name} no esta configurado")
    db = session_local()
    try:
        yield db
    finally:
        db.close()


def get_clientes_db() -> Generator[Session, None, None]:
    yield from _yield_session(ClientesSessionLocal, "CLIENTES_DATABASE_URL")


def get_ventas_db() -> Generator[Session, None, None]:
    yield from _yield_session(VentasSessionLocal, "VENTAS_DATABASE_URL")


def get_db() -> Generator[Session, None, None]:
    """Compatibilidad temporal: usa la BD Cliente cuando el codigo antiguo pide get_db."""
    yield from get_clientes_db()
