from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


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


class DocumentListItem(BaseModel):
    document_id: str
    title: str
    file_name: str
    edition: str
    pages: int
    nodes: int
    created_at: datetime
    run: RunResponse


class DocumentUpdate(BaseModel):
    """short_name is the name other manuals use for this one in their text ("PPM"). Empty clears it."""

    short_name: str | None = Field(None, max_length=50)


class ClauseDecision(BaseModel):
    """decision: one of the document's classes (GET .../clause-classes) or "not_a_rule"."""

    decision: str = Field(max_length=100)
    note: str = Field("", max_length=1000)


class ClauseDecided(BaseModel):
    clause_id: str
    decision: str | None
    note: str | None = None
    reviewer: str | None = None


class ClauseClasses(BaseModel):
    classes: list[str]


class DocumentUpdated(BaseModel):
    document_id: str
    title: str
    short_name: str | None


class DeleteResponse(BaseModel):
    document_id: str
    title: str
    deleted: dict[str, int]       # rows removed, by table
    warnings: list[str]           # clean-up outside the database that did not work


class NodeItem(BaseModel):
    node_id: str
    ordinal: int
    kind: str
    pdf_page: int
    page_end: int | None = None
    table_json: dict | None = None   # a table node: the whole table
    printed_page: str | None
    section_number: str | None
    role: str | None
    analysis_level: str
    clean_text: str


class NodePage(BaseModel):
    total: int
    offset: int
    limit: int
    nodes: list[NodeItem]


class ItemPage(BaseModel):
    """One page of rows for a review screen, with how many of each kind there are (for the filters)."""

    total: int
    offset: int
    limit: int
    items: list[dict[str, Any]]
    facets: dict[str, dict[str, int]]


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody
