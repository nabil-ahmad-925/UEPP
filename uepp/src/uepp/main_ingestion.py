from contextlib import asynccontextmanager

from fastapi import FastAPI

from uepp.api import routes_documents, routes_health, routes_ingestion
from uepp.api.errors import register_error_handlers
from uepp.config.settings import get_settings
from uepp.core.logging import configure_logging
from uepp.core.tracing import configure_tracing
from uepp.ingestion.context import Services
from uepp.services.ingestion_service import build_services


def create_app(services: Services | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configure_logging(None if services else get_settings().log_file)
        configure_tracing()
        app.state.services = services or build_services(get_settings())
        try:
            yield
        finally:
            if services is None:
                app.state.services.db.close()
                app.state.services.bm25.close()

    app = FastAPI(title="UEPP ingestion", version="0.1.0", lifespan=lifespan)
    register_error_handlers(app)
    app.include_router(routes_health.router)
    app.include_router(routes_ingestion.router)
    app.include_router(routes_documents.router)
    return app


app = create_app()
