"""Search app entry point. The websocket and graph are defined in brief 2 and are not built yet."""
from fastapi import FastAPI

from uepp.api import routes_health
from uepp.api.errors import register_error_handlers

app = FastAPI(title="UEPP search", version="0.1.0")
register_error_handlers(app)
app.include_router(routes_health.router)
