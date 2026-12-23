"""Start and resume runs, and wire the application's services."""
from datetime import datetime, timedelta, timezone

from uepp.repositories.gaps import select_gap_counts
from uepp.repositories.models import IngestionRun
from uepp.repositories.runs import select_latest_run, select_run
from uepp.config.settings import AppConfig, Settings
from uepp.core.db import Database
from uepp.core.errors import Conflict, NotFound
from uepp.core.logging import get_logger
from uepp.core.storage import build_storage
from uepp.core.tenant import Scope
from uepp.ingestion.context import Services
from uepp.ingestion.runner import run_ingestion
from uepp.llm.embeddings import build_embedder
from uepp.llm.factory import ConfigLLMFactory
from uepp.schemas.api import RunResponse
from uepp.schemas.enums import RunStatus
from uepp.tools.bm25_paradedb import ParadeDBIndex

log = get_logger(__name__)


def build_services(settings: Settings) -> Services:
    config = AppConfig(settings.config_dir)
    return Services(
        settings=settings, config=config, db=Database(settings.database_url, settings.db_pool_size),
        storage=build_storage(settings), llm=ConfigLLMFactory(config.models),
        embedder=build_embedder(settings.embedding_model), bm25=ParadeDBIndex(settings.paradedb_url),
    )


# Not traced: the upload page polls these every few seconds, and each call would be a LangSmith trace.
def latest_run(services: Services, scope: Scope, document_id: str) -> IngestionRun:
    with services.db.session() as session:
        run = select_latest_run(session, scope, document_id)
    if not run:
        raise NotFound("Document not found")
    return run


def ensure_startable(services: Services, run: IngestionRun) -> None:
    """Refuse a run another worker is processing; a stale one may be taken over."""
    limit = timedelta(minutes=services.config.ingestion["run"]["stale_after_minutes"])
    if run.status == RunStatus.RUNNING and datetime.now(timezone.utc) - run.updated_at < limit: 
        raise Conflict("The run is already in progress")


def public_error(error: str | None) -> str | None:
    """The error type only. Details can hold file paths or database text and stay in the logs."""
    return f"{error.split(':', 1)[0]} (details are in the server log)" if error else None


# Not traced either: polled, like latest_run.
def run_status(services: Services, scope: Scope, run_id: str) -> dict:
    with services.db.session() as session:
        run = select_run(session, scope, run_id)
        if not run:
            raise NotFound("Run not found")
        gaps = select_gap_counts(session, run.tenant_id, run_id)
    return RunResponse(
        run_id=run.run_id, document_id=run.document_id, status=run.status, stage_done=run.stage_done,
        failed_stage=run.failed_stage, error=public_error(run.error), gaps=gaps,
        created_at=run.created_at, updated_at=run.updated_at,
    ).model_dump()


def run_in_background(services: Services, scope: Scope, run_id: str) -> None:
    try:
        run_ingestion(services, scope, run_id)
    except Exception:
        # The failure is recorded on the run; this only keeps the server's task quiet.
        log.exception("background ingestion of run %s failed", run_id)
