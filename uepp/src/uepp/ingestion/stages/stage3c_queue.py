"""Stage 3c: optional review queue (step 28). It never blocks a run and writes nothing."""
from uepp.core.logging import get_logger
from uepp.ingestion.context import StageContext
from uepp.services.review_service import build_qa_queue

log = get_logger(__name__)


def process_queue(ctx: StageContext) -> None:
    doc_id = ctx.document["document_id"]
    try:
        queue = build_qa_queue(ctx.services, ctx.scope, doc_id)
        log.debug("review queue for %s: %d item(s)", doc_id, len(queue))
    except Exception:
        log.warning("review queue could not be built for %s", doc_id, exc_info=True)
