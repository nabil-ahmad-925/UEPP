from datetime import datetime

from pydantic import BaseModel


class DocumentResponse(BaseModel):
    document_id: str
    run_id: str
    title: str
    edition: str
    edition_date: str | None
    sha256: str
    visibility: str
    duplicate: bool


class IngestResponse(BaseModel):
    run_id: str
    status: str


class RunResponse(BaseModel):
    run_id: str
    document_id: str
    status: str
    stage_done: str | None
    failed_stage: str | None
    error: str | None
    gaps: dict[str, int]
    created_at: datetime
    updated_at: datetime


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody
