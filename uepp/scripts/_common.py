from uepp.config.settings import get_settings
from uepp.core.logging import configure_logging
from uepp.core.tracing import configure_tracing
from uepp.services.ingestion_service import build_services


def services():
    configure_logging()
    configure_tracing()
    return build_services(get_settings())
