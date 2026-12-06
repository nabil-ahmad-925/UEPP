from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Response, UploadFile

from uepp.api.deps import get_current_user, get_services, get_tenant
from uepp.core.errors import Forbidden, InvalidInput
from uepp.core.tenant import PUBLIC_TENANT, Principal, Scope
from uepp.ingestion.context import Services
from uepp.schemas.api import DocumentResponse, ErrorResponse, IngestResponse, RunResponse
from uepp.services import document_service, ingestion_service

ERRORS = {code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)}
router = APIRouter(responses=ERRORS)


@router.post("/documents", status_code=201, response_model=DocumentResponse)
def create_document(
    response: Response,
    background: BackgroundTasks,
    file: UploadFile = File(...),
    title: str = Form(..., min_length=1, max_length=300),
    visibility: Literal["private", "public"] = Form("private"),
    short_name: str | None = Form(None, max_length=50),
    edition: str | None = Form(None, max_length=100),
    edition_date: str | None = Form(None, max_length=50),
    full_sections: str | None = Form(None, max_length=2000, description="Comma-separated section numbers"),
    user: Principal = Depends(get_current_user),
    services: Services = Depends(get_services),
):
    """Register a PDF and start ingestion. Returns 200 with duplicate=true when already registered."""
    if visibility == "public" and user.role != services.settings.public_uploader_role:
        raise Forbidden("Publishing a public document needs the uploader role")
    limit = services.settings.max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise InvalidInput(f"File exceeds {services.settings.max_upload_mb} MB")
    result = document_service.register_document(
        services, user, data, title=title, file_name=file.filename or "document.pdf", visibility=visibility,
        short_name=short_name, edition=edition, edition_date=edition_date,
        full_sections=[s.strip() for s in (full_sections or "").split(",") if s.strip()] or None,
    )
    if result["duplicate"]:
        response.status_code = 200
    elif services.settings.auto_ingest:
        background.add_task(
            ingestion_service.run_in_background, services, Scope.for_user(user), result["run_id"])
    return result


@router.post("/documents/{document_id}/ingest", status_code=202, response_model=IngestResponse)
def ingest_document(
    document_id: UUID,
    background: BackgroundTasks,
    user: Principal = Depends(get_current_user),
    scope: Scope = Depends(get_tenant),
    services: Services = Depends(get_services),
):
    """Resume a failed run, or start one, in the background. 409 while it is running."""
    run = ingestion_service.latest_run(services, scope, str(document_id))
    if run.tenant_id == PUBLIC_TENANT and user.role != services.settings.public_uploader_role:
        raise Forbidden("Ingesting a public document needs the uploader role")
    ingestion_service.ensure_startable(services, run)
    if run.status != "complete":
        background.add_task(ingestion_service.run_in_background, services, scope, run.run_id)
    return {"run_id": run.run_id, "status": run.status}


@router.get("/runs/{run_id}", response_model=RunResponse)
def get_run(
    run_id: UUID, scope: Scope = Depends(get_tenant), services: Services = Depends(get_services)
):
    return ingestion_service.run_status(services, scope, str(run_id))
