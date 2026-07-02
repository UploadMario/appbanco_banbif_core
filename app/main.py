from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import admin_routes, auth_routes, cliente_routes, compat_routes, credito_routes, health_routes, sync_routes, ventas_routes
from app.core.config import settings
from app.core.exceptions import register_exception_handlers


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Core bancario movil para App Cliente, Fuerza de Ventas y Admin.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    app.include_router(health_routes.router)
    app.include_router(auth_routes.router, prefix=settings.api_v1_prefix)
    app.include_router(cliente_routes.router, prefix=settings.api_v1_prefix)
    app.include_router(ventas_routes.router, prefix=settings.api_v1_prefix)
    app.include_router(credito_routes.router, prefix=settings.api_v1_prefix)
    app.include_router(admin_routes.router, prefix=settings.api_v1_prefix)
    app.include_router(sync_routes.router, prefix=settings.api_v1_prefix)
    app.include_router(compat_routes.router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
