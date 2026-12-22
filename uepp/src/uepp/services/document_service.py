from uuid import UUID

import pymupdf

from uepp.repositories.documents import save_documents, select_document_by_hash
from uepp.repositories.gaps import save_gaps
from uepp.repositories.runs import save_new_run
from uepp.core.errors import InvalidInput
from uepp.core.ids import make_id, sha256_bytes
from uepp.core.tenant import PUBLIC_TENANT, Principal
from uepp.core.tracing import traceable
from uepp.ingestion.context import Services
from uepp.patterns import DATE, EDITION
from uepp.schemas.api import DocumentResponse
from uepp.schemas.database import (
    PublicDocumentsInsert,
    PublicIngestionRunsInsert,
    PublicProcessingGapsInsert,
)
from uepp.schemas.enums import EditionStatus, GapKind, RunStatus, Step, Visibility


def compute_hash(data: bytes) -> str:
    return sha256_bytes(data)


def detect_edition_and_date(first_pages: str) -> tuple[str | None, str | None]:
    edition = next((m.group(1) for p in EDITION if (m := p.search(first_pages))), None)
    date = DATE.search(first_pages)
    return edition, date.group() if date else None


def _first_pages(data: bytes, count: int) -> str:
    try:
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass:
                raise InvalidInput("The PDF is password protected")
            return "\n".join(doc[i].get_text("text") for i in range(min(count, doc.page_count)))
    except (pymupdf.FileDataError, pymupdf.EmptyFileError) as exc:
        raise InvalidInput("The file is not a readable PDF") from exc


@traceable
def register_document(
    services: Services, principal: Principal, data: bytes, *, title: str, file_name: str,
    visibility: str = Visibility.PRIVATE, short_name: str | None = None, edition: str | None = None,
    edition_date: str | None = None, full_sections: list[str] | None = None,
) -> dict:
    """Stage 1: store the PDF, its document record and its run. The same file twice is a duplicate."""
    check_upload(principal, data, visibility)
    sha = compute_hash(data)
    edition, edition_date = choose_edition(services, data, edition, edition_date)

    tenant = PUBLIC_TENANT if visibility == Visibility.PUBLIC else principal.tenant_id
    document_id = make_id(tenant, sha)
    run_id = make_id(document_id, "run")

    with services.db.session() as session: 
        document = select_document_by_hash(session, tenant, sha)
    duplicate = bool(document)
    if not duplicate:
        storage_path = f"{make_id(tenant)}/{document_id}.pdf"
        services.storage.save(storage_path, data)
        document = PublicDocumentsInsert(
            tenant_id=tenant, document_id=UUID(document_id), source_owner=principal.user_id,
            ingestion_run_id=UUID(run_id), title=title, short_name=short_name, file_name=file_name,
            storage_path=storage_path, sha256=sha, edition=edition, edition_date=edition_date,
        )
        save_new_document(services, document, full_sections)
        document = {**document, "document_id": document_id}  # the response takes the id as a string

    return DocumentResponse(
        **document, visibility=visibility, run_id=run_id, duplicate=duplicate,
    ).model_dump()


def check_upload(principal: Principal, data: bytes, visibility: str) -> None:
    if visibility not in list(Visibility):
        raise InvalidInput("visibility must be public or private")
    if visibility == Visibility.PRIVATE and principal.tenant_id == PUBLIC_TENANT:
        raise InvalidInput("The public tenant cannot own private documents")
    if not data.startswith(b"%PDF"):
        raise InvalidInput("Only PDF files are accepted")


def choose_edition(services: Services, data: bytes, edition: str | None,
                   edition_date: str | None) -> tuple[str, str | None]:
    """What the uploader typed wins over what is found on the first pages."""
    page_count = services.config.ingestion["layout"]["edition_pages"]
    found_edition, found_date = detect_edition_and_date(_first_pages(data, page_count))
    edition = edition or found_edition or edition_date or found_date or EditionStatus.UNRESOLVED
    return edition, edition_date or found_date


def save_new_document(services: Services, document: PublicDocumentsInsert, full_sections: list[str] | None) -> None:
    """Save the document, its run and any gap in one transaction."""
    tenant, run_id = document["tenant_id"], document["ingestion_run_id"]
    run = PublicIngestionRunsInsert(
        tenant_id=tenant, run_id=run_id, source_owner=document["source_owner"], ingestion_run_id=run_id,
        document_id=document["document_id"], status=RunStatus.REGISTERED, stage_done="1",
        full_sections=full_sections or None,
    )
    with services.db.session() as session:
        save_documents(session, tenant, [document], update=False)
        save_new_run(session, run)
        if document["edition"] == EditionStatus.UNRESOLVED or not document["edition_date"]:
            save_gaps(session, tenant, [missing_edition_gap(document)])


def missing_edition_gap(document: PublicDocumentsInsert) -> PublicProcessingGapsInsert:
    run_id, document_id = document["ingestion_run_id"], str(document["document_id"])
    return PublicProcessingGapsInsert(
        tenant_id=document["tenant_id"], gap_id=UUID(make_id(str(run_id), "edition", document_id)),
        source_owner=document["source_owner"], ingestion_run_id=run_id, document_id=document["document_id"],
        stage="1", step=Step.DETECT_EDITION_AND_DATE, kind=GapKind.MISSING_EDITION_OR_DATE, subject_id=document_id,
        detail=f"edition={str(document['edition'])!r}, date={document['edition_date']!r}",
    )
