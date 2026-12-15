"""Delete a file: its rows, its search copy and its stored PDF."""
from uepp.core.errors import Conflict, Forbidden, NotFound
from uepp.core.logging import get_logger
from uepp.core.tenant import PUBLIC_TENANT, Principal, Scope
from uepp.core.tracing import traceable
from uepp.ingestion.context import Services
from uepp.repositories.deletion import delete_document_rows
from uepp.repositories.documents import select_document
from uepp.repositories.runs import select_latest_run
from uepp.services.ingestion_service import ensure_startable

log = get_logger(__name__)


@traceable
def delete_document(services: Services, principal: Principal, scope: Scope, document_id: str) -> dict:
    """Remove a document and everything built from it. Refused while a run is working on it."""
    with services.db.session() as session:
        document = select_document(session, scope, document_id)
        if not document:
            raise NotFound("Document not found")
        owner = document["tenant_id"]
        if owner == PUBLIC_TENANT and principal.role != services.settings.public_uploader_role:
            raise Forbidden("Deleting a public document needs the uploader role")
        if owner != PUBLIC_TENANT and owner != principal.tenant_id:
            raise Forbidden("This document belongs to another client")
        run = select_latest_run(session, scope, document_id)
        if run:
            try:
                ensure_startable(services, run)
            except Conflict:
                raise Conflict("The file is still being ingested. Delete it when the run has finished or failed.")
        deleted = delete_document_rows(session, owner, document_id)

    # The database is the record, so it goes first. A failure below leaves harmless leftovers and is reported.
    warnings = []
    for what, action in (("search copy", lambda: services.bm25.prune(owner, document_id, [])),
                         ("stored PDF", lambda: services.storage.delete(document["storage_path"]))):
        try:
            action()
        except Exception:
            log.exception("deleting the %s of document %s failed", what, document_id)
            warnings.append(f"The {what} could not be removed")
    return {"document_id": document_id, "title": document["title"], "deleted": deleted, "warnings": warnings}
