from __future__ import annotations

import datetime
import uuid
from typing import (
    Annotated,
    Any,
    List,
    Literal,
    NotRequired,
    Optional,
    TypeAlias,
    TypedDict,
)

from pydantic import BaseModel, Field, Json



class PublicDocuments(BaseModel):
    created_at: datetime.datetime = Field(alias="created_at")
    document_id: uuid.UUID = Field(alias="document_id")
    edition: str = Field(alias="edition")
    edition_date: Optional[str] = Field(alias="edition_date")
    file_name: str = Field(alias="file_name")
    ingestion_run_id: uuid.UUID = Field(alias="ingestion_run_id")
    sha256: str = Field(alias="sha256")
    short_name: Optional[str] = Field(alias="short_name")
    source_owner: str = Field(alias="source_owner")
    storage_path: str = Field(alias="storage_path")
    supersedes_document_id: Optional[uuid.UUID] = Field(alias="supersedes_document_id")
    tenant_id: str = Field(alias="tenant_id")
    title: str = Field(alias="title")

class PublicDocumentsInsert(TypedDict):
    created_at: NotRequired[Annotated[datetime.datetime, Field(alias="created_at")]]
    document_id: Annotated[uuid.UUID, Field(alias="document_id")]
    edition: Annotated[str, Field(alias="edition")]
    edition_date: NotRequired[Annotated[Optional[str], Field(alias="edition_date")]]
    file_name: Annotated[str, Field(alias="file_name")]
    ingestion_run_id: Annotated[uuid.UUID, Field(alias="ingestion_run_id")]
    sha256: Annotated[str, Field(alias="sha256")]
    short_name: NotRequired[Annotated[Optional[str], Field(alias="short_name")]]
    source_owner: Annotated[str, Field(alias="source_owner")]
    storage_path: Annotated[str, Field(alias="storage_path")]
    supersedes_document_id: NotRequired[Annotated[Optional[uuid.UUID], Field(alias="supersedes_document_id")]]
    tenant_id: Annotated[str, Field(alias="tenant_id")]
    title: Annotated[str, Field(alias="title")]

class PublicDocumentsUpdate(TypedDict):
    created_at: NotRequired[Annotated[datetime.datetime, Field(alias="created_at")]]
    document_id: NotRequired[Annotated[uuid.UUID, Field(alias="document_id")]]
    edition: NotRequired[Annotated[str, Field(alias="edition")]]
    edition_date: NotRequired[Annotated[Optional[str], Field(alias="edition_date")]]
    file_name: NotRequired[Annotated[str, Field(alias="file_name")]]
    ingestion_run_id: NotRequired[Annotated[uuid.UUID, Field(alias="ingestion_run_id")]]
    sha256: NotRequired[Annotated[str, Field(alias="sha256")]]
    short_name: NotRequired[Annotated[Optional[str], Field(alias="short_name")]]
    source_owner: NotRequired[Annotated[str, Field(alias="source_owner")]]
    storage_path: NotRequired[Annotated[str, Field(alias="storage_path")]]
    supersedes_document_id: NotRequired[Annotated[Optional[uuid.UUID], Field(alias="supersedes_document_id")]]
    tenant_id: NotRequired[Annotated[str, Field(alias="tenant_id")]]
    title: NotRequired[Annotated[str, Field(alias="title")]]

class PublicIngestionRuns(BaseModel):
    claim_token: Optional[str] = Field(alias="claim_token")
    created_at: datetime.datetime = Field(alias="created_at")
    document_id: uuid.UUID = Field(alias="document_id")
    error: Optional[str] = Field(alias="error")
    failed_stage: Optional[str] = Field(alias="failed_stage")
    finished_at: Optional[datetime.datetime] = Field(alias="finished_at")
    full_sections: Optional[Json[Any]] = Field(alias="full_sections")
    ingestion_run_id: uuid.UUID = Field(alias="ingestion_run_id")
    run_id: uuid.UUID = Field(alias="run_id")
    source_owner: str = Field(alias="source_owner")
    stage_done: Optional[str] = Field(alias="stage_done")
    started_at: Optional[datetime.datetime] = Field(alias="started_at")
    status: str = Field(alias="status")
    tenant_id: str = Field(alias="tenant_id")
    updated_at: datetime.datetime = Field(alias="updated_at")

class PublicIngestionRunsInsert(TypedDict):
    claim_token: NotRequired[Annotated[Optional[str], Field(alias="claim_token")]]
    created_at: NotRequired[Annotated[datetime.datetime, Field(alias="created_at")]]
    document_id: Annotated[uuid.UUID, Field(alias="document_id")]
    error: NotRequired[Annotated[Optional[str], Field(alias="error")]]
    failed_stage: NotRequired[Annotated[Optional[str], Field(alias="failed_stage")]]
    finished_at: NotRequired[Annotated[Optional[datetime.datetime], Field(alias="finished_at")]]
    full_sections: NotRequired[Annotated[Optional[Json[Any]], Field(alias="full_sections")]]
    ingestion_run_id: Annotated[uuid.UUID, Field(alias="ingestion_run_id")]
    run_id: Annotated[uuid.UUID, Field(alias="run_id")]
    source_owner: Annotated[str, Field(alias="source_owner")]
    stage_done: NotRequired[Annotated[Optional[str], Field(alias="stage_done")]]
    started_at: NotRequired[Annotated[Optional[datetime.datetime], Field(alias="started_at")]]
    status: Annotated[str, Field(alias="status")]
    tenant_id: Annotated[str, Field(alias="tenant_id")]
    updated_at: NotRequired[Annotated[datetime.datetime, Field(alias="updated_at")]]

class PublicIngestionRunsUpdate(TypedDict):
    claim_token: NotRequired[Annotated[Optional[str], Field(alias="claim_token")]]
    created_at: NotRequired[Annotated[datetime.datetime, Field(alias="created_at")]]
    document_id: NotRequired[Annotated[uuid.UUID, Field(alias="document_id")]]
    error: NotRequired[Annotated[Optional[str], Field(alias="error")]]
    failed_stage: NotRequired[Annotated[Optional[str], Field(alias="failed_stage")]]
    finished_at: NotRequired[Annotated[Optional[datetime.datetime], Field(alias="finished_at")]]
    full_sections: NotRequired[Annotated[Optional[Json[Any]], Field(alias="full_sections")]]
    ingestion_run_id: NotRequired[Annotated[uuid.UUID, Field(alias="ingestion_run_id")]]
    run_id: NotRequired[Annotated[uuid.UUID, Field(alias="run_id")]]
    source_owner: NotRequired[Annotated[str, Field(alias="source_owner")]]
    stage_done: NotRequired[Annotated[Optional[str], Field(alias="stage_done")]]
    started_at: NotRequired[Annotated[Optional[datetime.datetime], Field(alias="started_at")]]
    status: NotRequired[Annotated[str, Field(alias="status")]]
    tenant_id: NotRequired[Annotated[str, Field(alias="tenant_id")]]
    updated_at: NotRequired[Annotated[datetime.datetime, Field(alias="updated_at")]]

class PublicDocumentPages(BaseModel):
    document_id: uuid.UUID = Field(alias="document_id")
    edition: str = Field(alias="edition")
    extraction_method: str = Field(alias="extraction_method")
    ingestion_run_id: uuid.UUID = Field(alias="ingestion_run_id")
    page_id: uuid.UUID = Field(alias="page_id")
    pdf_page: int = Field(alias="pdf_page")
    printed_page: Optional[str] = Field(alias="printed_page")
    raw_text: str = Field(alias="raw_text")
    revision_date: Optional[str] = Field(alias="revision_date")
    source_owner: str = Field(alias="source_owner")
    tenant_id: str = Field(alias="tenant_id")

class PublicDocumentPagesInsert(TypedDict):
    document_id: Annotated[uuid.UUID, Field(alias="document_id")]
    edition: Annotated[str, Field(alias="edition")]
    extraction_method: Annotated[str, Field(alias="extraction_method")]
    ingestion_run_id: Annotated[uuid.UUID, Field(alias="ingestion_run_id")]
    page_id: Annotated[uuid.UUID, Field(alias="page_id")]
    pdf_page: Annotated[int, Field(alias="pdf_page")]
    printed_page: NotRequired[Annotated[Optional[str], Field(alias="printed_page")]]
    raw_text: Annotated[str, Field(alias="raw_text")]
    revision_date: NotRequired[Annotated[Optional[str], Field(alias="revision_date")]]
    source_owner: Annotated[str, Field(alias="source_owner")]
    tenant_id: Annotated[str, Field(alias="tenant_id")]

class PublicDocumentPagesUpdate(TypedDict):
    document_id: NotRequired[Annotated[uuid.UUID, Field(alias="document_id")]]
    edition: NotRequired[Annotated[str, Field(alias="edition")]]
    extraction_method: NotRequired[Annotated[str, Field(alias="extraction_method")]]
    ingestion_run_id: NotRequired[Annotated[uuid.UUID, Field(alias="ingestion_run_id")]]
    page_id: NotRequired[Annotated[uuid.UUID, Field(alias="page_id")]]
    pdf_page: NotRequired[Annotated[int, Field(alias="pdf_page")]]
    printed_page: NotRequired[Annotated[Optional[str], Field(alias="printed_page")]]
    raw_text: NotRequired[Annotated[str, Field(alias="raw_text")]]
    revision_date: NotRequired[Annotated[Optional[str], Field(alias="revision_date")]]
    source_owner: NotRequired[Annotated[str, Field(alias="source_owner")]]
    tenant_id: NotRequired[Annotated[str, Field(alias="tenant_id")]]

class PublicSourceNodes(BaseModel):
    analysis_level: str = Field(alias="analysis_level")
    bbox: Json[Any] = Field(alias="bbox")
    bm25_synced_at: Optional[datetime.datetime] = Field(alias="bm25_synced_at")
    cells: Json[Any] = Field(alias="cells")
    clean_text: str = Field(alias="clean_text")
    doc_hash: str = Field(alias="doc_hash")
    document_id: uuid.UUID = Field(alias="document_id")
    edition: str = Field(alias="edition")
    embedding: Optional[list[Any]] = Field(alias="embedding")
    embedding_model: Optional[str] = Field(alias="embedding_model")
    explicit_references: Json[Any] = Field(alias="explicit_references")
    footnote_ids: Json[Any] = Field(alias="footnote_ids")
    formatting: Json[Any] = Field(alias="formatting")
    header_context: Json[Any] = Field(alias="header_context")
    ingestion_run_id: uuid.UUID = Field(alias="ingestion_run_id")
    kind: str = Field(alias="kind")
    modal_words: Json[Any] = Field(alias="modal_words")
    node_id: uuid.UUID = Field(alias="node_id")
    ordinal: int = Field(alias="ordinal")
    pdf_page: int = Field(alias="pdf_page")
    printed_page: Optional[str] = Field(alias="printed_page")
    raw_text: str = Field(alias="raw_text")
    revision_date: Optional[str] = Field(alias="revision_date")
    role: Optional[str] = Field(alias="role")
    row_key: Optional[str] = Field(alias="row_key")
    section_number: Optional[str] = Field(alias="section_number")
    section_path: Json[Any] = Field(alias="section_path")
    section_text_hash: str = Field(alias="section_text_hash")
    source_owner: str = Field(alias="source_owner")
    table_label: Optional[str] = Field(alias="table_label")
    tenant_id: str = Field(alias="tenant_id")

class PublicSourceNodesInsert(TypedDict):
    analysis_level: NotRequired[Annotated[str, Field(alias="analysis_level")]]
    bbox: Annotated[Json[Any], Field(alias="bbox")]
    bm25_synced_at: NotRequired[Annotated[Optional[datetime.datetime], Field(alias="bm25_synced_at")]]
    cells: NotRequired[Annotated[Json[Any], Field(alias="cells")]]
    clean_text: Annotated[str, Field(alias="clean_text")]
    doc_hash: Annotated[str, Field(alias="doc_hash")]
    document_id: Annotated[uuid.UUID, Field(alias="document_id")]
    edition: Annotated[str, Field(alias="edition")]
    embedding: NotRequired[Annotated[Optional[list[Any]], Field(alias="embedding")]]
    embedding_model: NotRequired[Annotated[Optional[str], Field(alias="embedding_model")]]
    explicit_references: NotRequired[Annotated[Json[Any], Field(alias="explicit_references")]]
    footnote_ids: NotRequired[Annotated[Json[Any], Field(alias="footnote_ids")]]
    formatting: NotRequired[Annotated[Json[Any], Field(alias="formatting")]]
    header_context: NotRequired[Annotated[Json[Any], Field(alias="header_context")]]
    ingestion_run_id: Annotated[uuid.UUID, Field(alias="ingestion_run_id")]
    kind: Annotated[str, Field(alias="kind")]
    modal_words: NotRequired[Annotated[Json[Any], Field(alias="modal_words")]]
    node_id: Annotated[uuid.UUID, Field(alias="node_id")]
    ordinal: Annotated[int, Field(alias="ordinal")]
    pdf_page: Annotated[int, Field(alias="pdf_page")]
    printed_page: NotRequired[Annotated[Optional[str], Field(alias="printed_page")]]
    raw_text: Annotated[str, Field(alias="raw_text")]
    revision_date: NotRequired[Annotated[Optional[str], Field(alias="revision_date")]]
    role: NotRequired[Annotated[Optional[str], Field(alias="role")]]
    row_key: NotRequired[Annotated[Optional[str], Field(alias="row_key")]]
    section_number: NotRequired[Annotated[Optional[str], Field(alias="section_number")]]
    section_path: NotRequired[Annotated[Json[Any], Field(alias="section_path")]]
    section_text_hash: Annotated[str, Field(alias="section_text_hash")]
    source_owner: Annotated[str, Field(alias="source_owner")]
    table_label: NotRequired[Annotated[Optional[str], Field(alias="table_label")]]
    tenant_id: Annotated[str, Field(alias="tenant_id")]

class PublicSourceNodesUpdate(TypedDict):
    analysis_level: NotRequired[Annotated[str, Field(alias="analysis_level")]]
    bbox: NotRequired[Annotated[Json[Any], Field(alias="bbox")]]
    bm25_synced_at: NotRequired[Annotated[Optional[datetime.datetime], Field(alias="bm25_synced_at")]]
    cells: NotRequired[Annotated[Json[Any], Field(alias="cells")]]
    clean_text: NotRequired[Annotated[str, Field(alias="clean_text")]]
    doc_hash: NotRequired[Annotated[str, Field(alias="doc_hash")]]
    document_id: NotRequired[Annotated[uuid.UUID, Field(alias="document_id")]]
    edition: NotRequired[Annotated[str, Field(alias="edition")]]
    embedding: NotRequired[Annotated[Optional[list[Any]], Field(alias="embedding")]]
    embedding_model: NotRequired[Annotated[Optional[str], Field(alias="embedding_model")]]
    explicit_references: NotRequired[Annotated[Json[Any], Field(alias="explicit_references")]]
    footnote_ids: NotRequired[Annotated[Json[Any], Field(alias="footnote_ids")]]
    formatting: NotRequired[Annotated[Json[Any], Field(alias="formatting")]]
    header_context: NotRequired[Annotated[Json[Any], Field(alias="header_context")]]
    ingestion_run_id: NotRequired[Annotated[uuid.UUID, Field(alias="ingestion_run_id")]]
    kind: NotRequired[Annotated[str, Field(alias="kind")]]
    modal_words: NotRequired[Annotated[Json[Any], Field(alias="modal_words")]]
    node_id: NotRequired[Annotated[uuid.UUID, Field(alias="node_id")]]
    ordinal: NotRequired[Annotated[int, Field(alias="ordinal")]]
    pdf_page: NotRequired[Annotated[int, Field(alias="pdf_page")]]
    printed_page: NotRequired[Annotated[Optional[str], Field(alias="printed_page")]]
    raw_text: NotRequired[Annotated[str, Field(alias="raw_text")]]
    revision_date: NotRequired[Annotated[Optional[str], Field(alias="revision_date")]]
    role: NotRequired[Annotated[Optional[str], Field(alias="role")]]
    row_key: NotRequired[Annotated[Optional[str], Field(alias="row_key")]]
    section_number: NotRequired[Annotated[Optional[str], Field(alias="section_number")]]
    section_path: NotRequired[Annotated[Json[Any], Field(alias="section_path")]]
    section_text_hash: NotRequired[Annotated[str, Field(alias="section_text_hash")]]
    source_owner: NotRequired[Annotated[str, Field(alias="source_owner")]]
    table_label: NotRequired[Annotated[Optional[str], Field(alias="table_label")]]
    tenant_id: NotRequired[Annotated[str, Field(alias="tenant_id")]]

class PublicRequirementClauses(BaseModel):
    class_basis: Optional[str] = Field(alias="class_basis")
    class_source: Optional[str] = Field(alias="class_source")
    class_status: str = Field(alias="class_status")
    clause_id: uuid.UUID = Field(alias="clause_id")
    clause_text: str = Field(alias="clause_text")
    compliance_decision: Optional[str] = Field(alias="compliance_decision")
    document_id: uuid.UUID = Field(alias="document_id")
    edition: str = Field(alias="edition")
    end_pos: int = Field(alias="end_pos")
    ingestion_run_id: uuid.UUID = Field(alias="ingestion_run_id")
    is_bold: bool = Field(alias="is_bold")
    is_underlined: bool = Field(alias="is_underlined")
    matched_index: Optional[str] = Field(alias="matched_index")
    matched_method: Optional[Json[Any]] = Field(alias="matched_method")
    matched_row_node_id: Optional[uuid.UUID] = Field(alias="matched_row_node_id")
    matched_subject: Optional[str] = Field(alias="matched_subject")
    matched_table: Optional[str] = Field(alias="matched_table")
    modal_word: Optional[str] = Field(alias="modal_word")
    node_id: uuid.UUID = Field(alias="node_id")
    ordinal: int = Field(alias="ordinal")
    proposal_status: str = Field(alias="proposal_status")
    requirement_class: Optional[str] = Field(alias="requirement_class")
    source_owner: str = Field(alias="source_owner")
    start_pos: int = Field(alias="start_pos")
    tenant_id: str = Field(alias="tenant_id")
    unresolved_reason: Optional[str] = Field(alias="unresolved_reason")

class PublicRequirementClausesInsert(TypedDict):
    class_basis: NotRequired[Annotated[Optional[str], Field(alias="class_basis")]]
    class_source: NotRequired[Annotated[Optional[str], Field(alias="class_source")]]
    class_status: Annotated[str, Field(alias="class_status")]
    clause_id: Annotated[uuid.UUID, Field(alias="clause_id")]
    clause_text: Annotated[str, Field(alias="clause_text")]
    compliance_decision: NotRequired[Annotated[Optional[str], Field(alias="compliance_decision")]]
    document_id: Annotated[uuid.UUID, Field(alias="document_id")]
    edition: Annotated[str, Field(alias="edition")]
    end_pos: Annotated[int, Field(alias="end_pos")]
    ingestion_run_id: Annotated[uuid.UUID, Field(alias="ingestion_run_id")]
    is_bold: Annotated[bool, Field(alias="is_bold")]
    is_underlined: Annotated[bool, Field(alias="is_underlined")]
    matched_index: NotRequired[Annotated[Optional[str], Field(alias="matched_index")]]
    matched_method: NotRequired[Annotated[Optional[Json[Any]], Field(alias="matched_method")]]
    matched_row_node_id: NotRequired[Annotated[Optional[uuid.UUID], Field(alias="matched_row_node_id")]]
    matched_subject: NotRequired[Annotated[Optional[str], Field(alias="matched_subject")]]
    matched_table: NotRequired[Annotated[Optional[str], Field(alias="matched_table")]]
    modal_word: NotRequired[Annotated[Optional[str], Field(alias="modal_word")]]
    node_id: Annotated[uuid.UUID, Field(alias="node_id")]
    ordinal: Annotated[int, Field(alias="ordinal")]
    proposal_status: NotRequired[Annotated[str, Field(alias="proposal_status")]]
    requirement_class: NotRequired[Annotated[Optional[str], Field(alias="requirement_class")]]
    source_owner: Annotated[str, Field(alias="source_owner")]
    start_pos: Annotated[int, Field(alias="start_pos")]
    tenant_id: Annotated[str, Field(alias="tenant_id")]
    unresolved_reason: NotRequired[Annotated[Optional[str], Field(alias="unresolved_reason")]]

class PublicRequirementClausesUpdate(TypedDict):
    class_basis: NotRequired[Annotated[Optional[str], Field(alias="class_basis")]]
    class_source: NotRequired[Annotated[Optional[str], Field(alias="class_source")]]
    class_status: NotRequired[Annotated[str, Field(alias="class_status")]]
    clause_id: NotRequired[Annotated[uuid.UUID, Field(alias="clause_id")]]
    clause_text: NotRequired[Annotated[str, Field(alias="clause_text")]]
    compliance_decision: NotRequired[Annotated[Optional[str], Field(alias="compliance_decision")]]
    document_id: NotRequired[Annotated[uuid.UUID, Field(alias="document_id")]]
    edition: NotRequired[Annotated[str, Field(alias="edition")]]
    end_pos: NotRequired[Annotated[int, Field(alias="end_pos")]]
    ingestion_run_id: NotRequired[Annotated[uuid.UUID, Field(alias="ingestion_run_id")]]
    is_bold: NotRequired[Annotated[bool, Field(alias="is_bold")]]
    is_underlined: NotRequired[Annotated[bool, Field(alias="is_underlined")]]
    matched_index: NotRequired[Annotated[Optional[str], Field(alias="matched_index")]]
    matched_method: NotRequired[Annotated[Optional[Json[Any]], Field(alias="matched_method")]]
    matched_row_node_id: NotRequired[Annotated[Optional[uuid.UUID], Field(alias="matched_row_node_id")]]
    matched_subject: NotRequired[Annotated[Optional[str], Field(alias="matched_subject")]]
    matched_table: NotRequired[Annotated[Optional[str], Field(alias="matched_table")]]
    modal_word: NotRequired[Annotated[Optional[str], Field(alias="modal_word")]]
    node_id: NotRequired[Annotated[uuid.UUID, Field(alias="node_id")]]
    ordinal: NotRequired[Annotated[int, Field(alias="ordinal")]]
    proposal_status: NotRequired[Annotated[str, Field(alias="proposal_status")]]
    requirement_class: NotRequired[Annotated[Optional[str], Field(alias="requirement_class")]]
    source_owner: NotRequired[Annotated[str, Field(alias="source_owner")]]
    start_pos: NotRequired[Annotated[int, Field(alias="start_pos")]]
    tenant_id: NotRequired[Annotated[str, Field(alias="tenant_id")]]
    unresolved_reason: NotRequired[Annotated[Optional[str], Field(alias="unresolved_reason")]]

class PublicAuthorityModels(BaseModel):
    authority_model_id: uuid.UUID = Field(alias="authority_model_id")
    cross_check: Json[Any] = Field(alias="cross_check")
    document_id: uuid.UUID = Field(alias="document_id")
    edition: str = Field(alias="edition")
    evidence_types: Json[Any] = Field(alias="evidence_types")
    ingestion_run_id: uuid.UUID = Field(alias="ingestion_run_id")
    methods: Json[Any] = Field(alias="methods")
    order_of_use: Json[Any] = Field(alias="order_of_use")
    source_owner: str = Field(alias="source_owner")
    status: str = Field(alias="status")
    tenant_id: str = Field(alias="tenant_id")
    unresolved_reason: Optional[str] = Field(alias="unresolved_reason")

class PublicAuthorityModelsInsert(TypedDict):
    authority_model_id: Annotated[uuid.UUID, Field(alias="authority_model_id")]
    cross_check: Annotated[Json[Any], Field(alias="cross_check")]
    document_id: Annotated[uuid.UUID, Field(alias="document_id")]
    edition: Annotated[str, Field(alias="edition")]
    evidence_types: Annotated[Json[Any], Field(alias="evidence_types")]
    ingestion_run_id: Annotated[uuid.UUID, Field(alias="ingestion_run_id")]
    methods: Annotated[Json[Any], Field(alias="methods")]
    order_of_use: Annotated[Json[Any], Field(alias="order_of_use")]
    source_owner: Annotated[str, Field(alias="source_owner")]
    status: Annotated[str, Field(alias="status")]
    tenant_id: Annotated[str, Field(alias="tenant_id")]
    unresolved_reason: NotRequired[Annotated[Optional[str], Field(alias="unresolved_reason")]]

class PublicAuthorityModelsUpdate(TypedDict):
    authority_model_id: NotRequired[Annotated[uuid.UUID, Field(alias="authority_model_id")]]
    cross_check: NotRequired[Annotated[Json[Any], Field(alias="cross_check")]]
    document_id: NotRequired[Annotated[uuid.UUID, Field(alias="document_id")]]
    edition: NotRequired[Annotated[str, Field(alias="edition")]]
    evidence_types: NotRequired[Annotated[Json[Any], Field(alias="evidence_types")]]
    ingestion_run_id: NotRequired[Annotated[uuid.UUID, Field(alias="ingestion_run_id")]]
    methods: NotRequired[Annotated[Json[Any], Field(alias="methods")]]
    order_of_use: NotRequired[Annotated[Json[Any], Field(alias="order_of_use")]]
    source_owner: NotRequired[Annotated[str, Field(alias="source_owner")]]
    status: NotRequired[Annotated[str, Field(alias="status")]]
    tenant_id: NotRequired[Annotated[str, Field(alias="tenant_id")]]
    unresolved_reason: NotRequired[Annotated[Optional[str], Field(alias="unresolved_reason")]]

class PublicRepairLog(BaseModel):
    after_text: str = Field(alias="after_text")
    before_text: str = Field(alias="before_text")
    document_id: uuid.UUID = Field(alias="document_id")
    edition: str = Field(alias="edition")
    end_pos: int = Field(alias="end_pos")
    ingestion_run_id: uuid.UUID = Field(alias="ingestion_run_id")
    node_id: uuid.UUID = Field(alias="node_id")
    repair_id: uuid.UUID = Field(alias="repair_id")
    repair_type: str = Field(alias="repair_type")
    seq: int = Field(alias="seq")
    source_owner: str = Field(alias="source_owner")
    start_pos: int = Field(alias="start_pos")
    tenant_id: str = Field(alias="tenant_id")

class PublicRepairLogInsert(TypedDict):
    after_text: Annotated[str, Field(alias="after_text")]
    before_text: Annotated[str, Field(alias="before_text")]
    document_id: Annotated[uuid.UUID, Field(alias="document_id")]
    edition: Annotated[str, Field(alias="edition")]
    end_pos: Annotated[int, Field(alias="end_pos")]
    ingestion_run_id: Annotated[uuid.UUID, Field(alias="ingestion_run_id")]
    node_id: Annotated[uuid.UUID, Field(alias="node_id")]
    repair_id: Annotated[uuid.UUID, Field(alias="repair_id")]
    repair_type: Annotated[str, Field(alias="repair_type")]
    seq: Annotated[int, Field(alias="seq")]
    source_owner: Annotated[str, Field(alias="source_owner")]
    start_pos: Annotated[int, Field(alias="start_pos")]
    tenant_id: Annotated[str, Field(alias="tenant_id")]

class PublicRepairLogUpdate(TypedDict):
    after_text: NotRequired[Annotated[str, Field(alias="after_text")]]
    before_text: NotRequired[Annotated[str, Field(alias="before_text")]]
    document_id: NotRequired[Annotated[uuid.UUID, Field(alias="document_id")]]
    edition: NotRequired[Annotated[str, Field(alias="edition")]]
    end_pos: NotRequired[Annotated[int, Field(alias="end_pos")]]
    ingestion_run_id: NotRequired[Annotated[uuid.UUID, Field(alias="ingestion_run_id")]]
    node_id: NotRequired[Annotated[uuid.UUID, Field(alias="node_id")]]
    repair_id: NotRequired[Annotated[uuid.UUID, Field(alias="repair_id")]]
    repair_type: NotRequired[Annotated[str, Field(alias="repair_type")]]
    seq: NotRequired[Annotated[int, Field(alias="seq")]]
    source_owner: NotRequired[Annotated[str, Field(alias="source_owner")]]
    start_pos: NotRequired[Annotated[int, Field(alias="start_pos")]]
    tenant_id: NotRequired[Annotated[str, Field(alias="tenant_id")]]

class PublicProcessingGaps(BaseModel):
    detail: str = Field(alias="detail")
    document_id: uuid.UUID = Field(alias="document_id")
    gap_id: uuid.UUID = Field(alias="gap_id")
    ingestion_run_id: uuid.UUID = Field(alias="ingestion_run_id")
    kind: str = Field(alias="kind")
    source_owner: str = Field(alias="source_owner")
    stage: str = Field(alias="stage")
    step: str = Field(alias="step")
    subject_id: str = Field(alias="subject_id")
    tenant_id: str = Field(alias="tenant_id")

class PublicProcessingGapsInsert(TypedDict):
    detail: Annotated[str, Field(alias="detail")]
    document_id: Annotated[uuid.UUID, Field(alias="document_id")]
    gap_id: Annotated[uuid.UUID, Field(alias="gap_id")]
    ingestion_run_id: Annotated[uuid.UUID, Field(alias="ingestion_run_id")]
    kind: Annotated[str, Field(alias="kind")]
    source_owner: Annotated[str, Field(alias="source_owner")]
    stage: Annotated[str, Field(alias="stage")]
    step: Annotated[str, Field(alias="step")]
    subject_id: Annotated[str, Field(alias="subject_id")]
    tenant_id: Annotated[str, Field(alias="tenant_id")]

class PublicProcessingGapsUpdate(TypedDict):
    detail: NotRequired[Annotated[str, Field(alias="detail")]]
    document_id: NotRequired[Annotated[uuid.UUID, Field(alias="document_id")]]
    gap_id: NotRequired[Annotated[uuid.UUID, Field(alias="gap_id")]]
    ingestion_run_id: NotRequired[Annotated[uuid.UUID, Field(alias="ingestion_run_id")]]
    kind: NotRequired[Annotated[str, Field(alias="kind")]]
    source_owner: NotRequired[Annotated[str, Field(alias="source_owner")]]
    stage: NotRequired[Annotated[str, Field(alias="stage")]]
    step: NotRequired[Annotated[str, Field(alias="step")]]
    subject_id: NotRequired[Annotated[str, Field(alias="subject_id")]]
    tenant_id: NotRequired[Annotated[str, Field(alias="tenant_id")]]

class PublicRegressionRuns(BaseModel):
    actual: Json[Any] = Field(alias="actual")
    evidence: Optional[Json[Any]] = Field(alias="evidence")
    expected: Json[Any] = Field(alias="expected")
    ingestion_run_id: Optional[uuid.UUID] = Field(alias="ingestion_run_id")
    input: Json[Any] = Field(alias="input")
    missing_items: Json[Any] = Field(alias="missing_items")
    passed: bool = Field(alias="passed")
    regression_run_id: uuid.UUID = Field(alias="regression_run_id")
    run_at: datetime.datetime = Field(alias="run_at")
    source_owner: str = Field(alias="source_owner")
    tenant_id: str = Field(alias="tenant_id")
    test_id: str = Field(alias="test_id")
    unresolved_issue: Optional[str] = Field(alias="unresolved_issue")
    wrong_items: Json[Any] = Field(alias="wrong_items")

class PublicRegressionRunsInsert(TypedDict):
    actual: Annotated[Json[Any], Field(alias="actual")]
    evidence: NotRequired[Annotated[Optional[Json[Any]], Field(alias="evidence")]]
    expected: Annotated[Json[Any], Field(alias="expected")]
    ingestion_run_id: NotRequired[Annotated[Optional[uuid.UUID], Field(alias="ingestion_run_id")]]
    input: Annotated[Json[Any], Field(alias="input")]
    missing_items: NotRequired[Annotated[Json[Any], Field(alias="missing_items")]]
    passed: Annotated[bool, Field(alias="passed")]
    regression_run_id: Annotated[uuid.UUID, Field(alias="regression_run_id")]
    run_at: NotRequired[Annotated[datetime.datetime, Field(alias="run_at")]]
    source_owner: Annotated[str, Field(alias="source_owner")]
    tenant_id: Annotated[str, Field(alias="tenant_id")]
    test_id: Annotated[str, Field(alias="test_id")]
    unresolved_issue: NotRequired[Annotated[Optional[str], Field(alias="unresolved_issue")]]
    wrong_items: NotRequired[Annotated[Json[Any], Field(alias="wrong_items")]]

class PublicRegressionRunsUpdate(TypedDict):
    actual: NotRequired[Annotated[Json[Any], Field(alias="actual")]]
    evidence: NotRequired[Annotated[Optional[Json[Any]], Field(alias="evidence")]]
    expected: NotRequired[Annotated[Json[Any], Field(alias="expected")]]
    ingestion_run_id: NotRequired[Annotated[Optional[uuid.UUID], Field(alias="ingestion_run_id")]]
    input: NotRequired[Annotated[Json[Any], Field(alias="input")]]
    missing_items: NotRequired[Annotated[Json[Any], Field(alias="missing_items")]]
    passed: NotRequired[Annotated[bool, Field(alias="passed")]]
    regression_run_id: NotRequired[Annotated[uuid.UUID, Field(alias="regression_run_id")]]
    run_at: NotRequired[Annotated[datetime.datetime, Field(alias="run_at")]]
    source_owner: NotRequired[Annotated[str, Field(alias="source_owner")]]
    tenant_id: NotRequired[Annotated[str, Field(alias="tenant_id")]]
    test_id: NotRequired[Annotated[str, Field(alias="test_id")]]
    unresolved_issue: NotRequired[Annotated[Optional[str], Field(alias="unresolved_issue")]]
    wrong_items: NotRequired[Annotated[Json[Any], Field(alias="wrong_items")]]

class PublicConcepts(BaseModel):
    canonical_name: str = Field(alias="canonical_name")
    concept_id: uuid.UUID = Field(alias="concept_id")
    description: Optional[str] = Field(alias="description")
    ingestion_run_id: uuid.UUID = Field(alias="ingestion_run_id")
    normalized_name: str = Field(alias="normalized_name")
    properties: Json[Any] = Field(alias="properties")
    public_concept_id: Optional[uuid.UUID] = Field(alias="public_concept_id")
    source_owner: str = Field(alias="source_owner")
    tenant_id: str = Field(alias="tenant_id")
    uncertainty: Optional[str] = Field(alias="uncertainty")

class PublicConceptsInsert(TypedDict):
    canonical_name: Annotated[str, Field(alias="canonical_name")]
    concept_id: Annotated[uuid.UUID, Field(alias="concept_id")]
    description: NotRequired[Annotated[Optional[str], Field(alias="description")]]
    ingestion_run_id: Annotated[uuid.UUID, Field(alias="ingestion_run_id")]
    normalized_name: Annotated[str, Field(alias="normalized_name")]
    properties: NotRequired[Annotated[Json[Any], Field(alias="properties")]]
    public_concept_id: NotRequired[Annotated[Optional[uuid.UUID], Field(alias="public_concept_id")]]
    source_owner: Annotated[str, Field(alias="source_owner")]
    tenant_id: Annotated[str, Field(alias="tenant_id")]
    uncertainty: NotRequired[Annotated[Optional[str], Field(alias="uncertainty")]]

class PublicConceptsUpdate(TypedDict):
    canonical_name: NotRequired[Annotated[str, Field(alias="canonical_name")]]
    concept_id: NotRequired[Annotated[uuid.UUID, Field(alias="concept_id")]]
    description: NotRequired[Annotated[Optional[str], Field(alias="description")]]
    ingestion_run_id: NotRequired[Annotated[uuid.UUID, Field(alias="ingestion_run_id")]]
    normalized_name: NotRequired[Annotated[str, Field(alias="normalized_name")]]
    properties: NotRequired[Annotated[Json[Any], Field(alias="properties")]]
    public_concept_id: NotRequired[Annotated[Optional[uuid.UUID], Field(alias="public_concept_id")]]
    source_owner: NotRequired[Annotated[str, Field(alias="source_owner")]]
    tenant_id: NotRequired[Annotated[str, Field(alias="tenant_id")]]
    uncertainty: NotRequired[Annotated[Optional[str], Field(alias="uncertainty")]]

class PublicConceptAliases(BaseModel):
    alias: str = Field(alias="alias")
    alias_id: uuid.UUID = Field(alias="alias_id")
    concept_id: uuid.UUID = Field(alias="concept_id")
    document_id: uuid.UUID = Field(alias="document_id")
    ingestion_run_id: uuid.UUID = Field(alias="ingestion_run_id")
    node_id: uuid.UUID = Field(alias="node_id")
    normalized_alias: str = Field(alias="normalized_alias")
    quote: str = Field(alias="quote")
    review_status: str = Field(alias="review_status")
    source_owner: str = Field(alias="source_owner")
    tenant_id: str = Field(alias="tenant_id")

class PublicConceptAliasesInsert(TypedDict):
    alias: Annotated[str, Field(alias="alias")]
    alias_id: Annotated[uuid.UUID, Field(alias="alias_id")]
    concept_id: Annotated[uuid.UUID, Field(alias="concept_id")]
    document_id: Annotated[uuid.UUID, Field(alias="document_id")]
    ingestion_run_id: Annotated[uuid.UUID, Field(alias="ingestion_run_id")]
    node_id: Annotated[uuid.UUID, Field(alias="node_id")]
    normalized_alias: Annotated[str, Field(alias="normalized_alias")]
    quote: Annotated[str, Field(alias="quote")]
    review_status: NotRequired[Annotated[str, Field(alias="review_status")]]
    source_owner: Annotated[str, Field(alias="source_owner")]
    tenant_id: Annotated[str, Field(alias="tenant_id")]

class PublicConceptAliasesUpdate(TypedDict):
    alias: NotRequired[Annotated[str, Field(alias="alias")]]
    alias_id: NotRequired[Annotated[uuid.UUID, Field(alias="alias_id")]]
    concept_id: NotRequired[Annotated[uuid.UUID, Field(alias="concept_id")]]
    document_id: NotRequired[Annotated[uuid.UUID, Field(alias="document_id")]]
    ingestion_run_id: NotRequired[Annotated[uuid.UUID, Field(alias="ingestion_run_id")]]
    node_id: NotRequired[Annotated[uuid.UUID, Field(alias="node_id")]]
    normalized_alias: NotRequired[Annotated[str, Field(alias="normalized_alias")]]
    quote: NotRequired[Annotated[str, Field(alias="quote")]]
    review_status: NotRequired[Annotated[str, Field(alias="review_status")]]
    source_owner: NotRequired[Annotated[str, Field(alias="source_owner")]]
    tenant_id: NotRequired[Annotated[str, Field(alias="tenant_id")]]

class PublicConceptEvidence(BaseModel):
    alias_id: Optional[uuid.UUID] = Field(alias="alias_id")
    concept_id: uuid.UUID = Field(alias="concept_id")
    doc_hash: str = Field(alias="doc_hash")
    document_id: uuid.UUID = Field(alias="document_id")
    edition: str = Field(alias="edition")
    evidence_id: uuid.UUID = Field(alias="evidence_id")
    ingestion_run_id: uuid.UUID = Field(alias="ingestion_run_id")
    location: Json[Any] = Field(alias="location")
    node_id: uuid.UUID = Field(alias="node_id")
    quote: str = Field(alias="quote")
    reason: str = Field(alias="reason")
    source_owner: str = Field(alias="source_owner")
    tenant_id: str = Field(alias="tenant_id")

class PublicConceptEvidenceInsert(TypedDict):
    alias_id: NotRequired[Annotated[Optional[uuid.UUID], Field(alias="alias_id")]]
    concept_id: Annotated[uuid.UUID, Field(alias="concept_id")]
    doc_hash: Annotated[str, Field(alias="doc_hash")]
    document_id: Annotated[uuid.UUID, Field(alias="document_id")]
    edition: Annotated[str, Field(alias="edition")]
    evidence_id: Annotated[uuid.UUID, Field(alias="evidence_id")]
    ingestion_run_id: Annotated[uuid.UUID, Field(alias="ingestion_run_id")]
    location: Annotated[Json[Any], Field(alias="location")]
    node_id: Annotated[uuid.UUID, Field(alias="node_id")]
    quote: Annotated[str, Field(alias="quote")]
    reason: Annotated[str, Field(alias="reason")]
    source_owner: Annotated[str, Field(alias="source_owner")]
    tenant_id: Annotated[str, Field(alias="tenant_id")]

class PublicConceptEvidenceUpdate(TypedDict):
    alias_id: NotRequired[Annotated[Optional[uuid.UUID], Field(alias="alias_id")]]
    concept_id: NotRequired[Annotated[uuid.UUID, Field(alias="concept_id")]]
    doc_hash: NotRequired[Annotated[str, Field(alias="doc_hash")]]
    document_id: NotRequired[Annotated[uuid.UUID, Field(alias="document_id")]]
    edition: NotRequired[Annotated[str, Field(alias="edition")]]
    evidence_id: NotRequired[Annotated[uuid.UUID, Field(alias="evidence_id")]]
    ingestion_run_id: NotRequired[Annotated[uuid.UUID, Field(alias="ingestion_run_id")]]
    location: NotRequired[Annotated[Json[Any], Field(alias="location")]]
    node_id: NotRequired[Annotated[uuid.UUID, Field(alias="node_id")]]
    quote: NotRequired[Annotated[str, Field(alias="quote")]]
    reason: NotRequired[Annotated[str, Field(alias="reason")]]
    source_owner: NotRequired[Annotated[str, Field(alias="source_owner")]]
    tenant_id: NotRequired[Annotated[str, Field(alias="tenant_id")]]

class PublicNodeConcepts(BaseModel):
    concept_id: uuid.UUID = Field(alias="concept_id")
    document_id: uuid.UUID = Field(alias="document_id")
    edition: str = Field(alias="edition")
    ingestion_run_id: uuid.UUID = Field(alias="ingestion_run_id")
    node_concept_id: uuid.UUID = Field(alias="node_concept_id")
    node_id: uuid.UUID = Field(alias="node_id")
    origin: str = Field(alias="origin")
    source_owner: str = Field(alias="source_owner")
    tenant_id: str = Field(alias="tenant_id")

class PublicNodeConceptsInsert(TypedDict):
    concept_id: Annotated[uuid.UUID, Field(alias="concept_id")]
    document_id: Annotated[uuid.UUID, Field(alias="document_id")]
    edition: Annotated[str, Field(alias="edition")]
    ingestion_run_id: Annotated[uuid.UUID, Field(alias="ingestion_run_id")]
    node_concept_id: Annotated[uuid.UUID, Field(alias="node_concept_id")]
    node_id: Annotated[uuid.UUID, Field(alias="node_id")]
    origin: Annotated[str, Field(alias="origin")]
    source_owner: Annotated[str, Field(alias="source_owner")]
    tenant_id: Annotated[str, Field(alias="tenant_id")]

class PublicNodeConceptsUpdate(TypedDict):
    concept_id: NotRequired[Annotated[uuid.UUID, Field(alias="concept_id")]]
    document_id: NotRequired[Annotated[uuid.UUID, Field(alias="document_id")]]
    edition: NotRequired[Annotated[str, Field(alias="edition")]]
    ingestion_run_id: NotRequired[Annotated[uuid.UUID, Field(alias="ingestion_run_id")]]
    node_concept_id: NotRequired[Annotated[uuid.UUID, Field(alias="node_concept_id")]]
    node_id: NotRequired[Annotated[uuid.UUID, Field(alias="node_id")]]
    origin: NotRequired[Annotated[str, Field(alias="origin")]]
    source_owner: NotRequired[Annotated[str, Field(alias="source_owner")]]
    tenant_id: NotRequired[Annotated[str, Field(alias="tenant_id")]]

class PublicCandidatePairs(BaseModel):
    based_on_unreviewed_concepts: bool = Field(alias="based_on_unreviewed_concepts")
    document_id: uuid.UUID = Field(alias="document_id")
    drop_reason: Optional[str] = Field(alias="drop_reason")
    ingestion_run_id: uuid.UUID = Field(alias="ingestion_run_id")
    pair_id: uuid.UUID = Field(alias="pair_id")
    score: float = Field(alias="score")
    signals: Json[Any] = Field(alias="signals")
    source_node_id: uuid.UUID = Field(alias="source_node_id")
    source_owner: str = Field(alias="source_owner")
    status: str = Field(alias="status")
    target_node_id: uuid.UUID = Field(alias="target_node_id")
    tenant_id: str = Field(alias="tenant_id")

class PublicCandidatePairsInsert(TypedDict):
    based_on_unreviewed_concepts: Annotated[bool, Field(alias="based_on_unreviewed_concepts")]
    document_id: Annotated[uuid.UUID, Field(alias="document_id")]
    drop_reason: NotRequired[Annotated[Optional[str], Field(alias="drop_reason")]]
    ingestion_run_id: Annotated[uuid.UUID, Field(alias="ingestion_run_id")]
    pair_id: Annotated[uuid.UUID, Field(alias="pair_id")]
    score: Annotated[float, Field(alias="score")]
    signals: Annotated[Json[Any], Field(alias="signals")]
    source_node_id: Annotated[uuid.UUID, Field(alias="source_node_id")]
    source_owner: Annotated[str, Field(alias="source_owner")]
    status: Annotated[str, Field(alias="status")]
    target_node_id: Annotated[uuid.UUID, Field(alias="target_node_id")]
    tenant_id: Annotated[str, Field(alias="tenant_id")]

class PublicCandidatePairsUpdate(TypedDict):
    based_on_unreviewed_concepts: NotRequired[Annotated[bool, Field(alias="based_on_unreviewed_concepts")]]
    document_id: NotRequired[Annotated[uuid.UUID, Field(alias="document_id")]]
    drop_reason: NotRequired[Annotated[Optional[str], Field(alias="drop_reason")]]
    ingestion_run_id: NotRequired[Annotated[uuid.UUID, Field(alias="ingestion_run_id")]]
    pair_id: NotRequired[Annotated[uuid.UUID, Field(alias="pair_id")]]
    score: NotRequired[Annotated[float, Field(alias="score")]]
    signals: NotRequired[Annotated[Json[Any], Field(alias="signals")]]
    source_node_id: NotRequired[Annotated[uuid.UUID, Field(alias="source_node_id")]]
    source_owner: NotRequired[Annotated[str, Field(alias="source_owner")]]
    status: NotRequired[Annotated[str, Field(alias="status")]]
    target_node_id: NotRequired[Annotated[uuid.UUID, Field(alias="target_node_id")]]
    tenant_id: NotRequired[Annotated[str, Field(alias="tenant_id")]]

class PublicRelationships(BaseModel):
    conditions: Json[Any] = Field(alias="conditions")
    confidence: Optional[float] = Field(alias="confidence")
    details: Json[Any] = Field(alias="details")
    direction_verified: Optional[str] = Field(alias="direction_verified")
    doc_hash: Optional[str] = Field(alias="doc_hash")
    document_id: uuid.UUID = Field(alias="document_id")
    evidence_node_id: Optional[uuid.UUID] = Field(alias="evidence_node_id")
    evidence_quote: str = Field(alias="evidence_quote")
    evidence_status: str = Field(alias="evidence_status")
    evidence_sufficiency: Optional[str] = Field(alias="evidence_sufficiency")
    ingestion_run_id: uuid.UUID = Field(alias="ingestion_run_id")
    justification: Optional[str] = Field(alias="justification")
    location: Optional[Json[Any]] = Field(alias="location")
    quote_verified: str = Field(alias="quote_verified")
    reasoning_note: Optional[str] = Field(alias="reasoning_note")
    reasoning_verified: Optional[str] = Field(alias="reasoning_verified")
    relationship_id: uuid.UUID = Field(alias="relationship_id")
    review_status: str = Field(alias="review_status")
    scope_verified: Optional[str] = Field(alias="scope_verified")
    source_document_id: uuid.UUID = Field(alias="source_document_id")
    source_edition: str = Field(alias="source_edition")
    source_id: uuid.UUID = Field(alias="source_id")
    source_kind: str = Field(alias="source_kind")
    source_owner: str = Field(alias="source_owner")
    status_reason: Optional[str] = Field(alias="status_reason")
    target_document_id: uuid.UUID = Field(alias="target_document_id")
    target_edition: str = Field(alias="target_edition")
    target_id: uuid.UUID = Field(alias="target_id")
    target_kind: str = Field(alias="target_kind")
    tenant_id: str = Field(alias="tenant_id")
    type: str = Field(alias="type")
    type_basis: str = Field(alias="type_basis")
    uncertainty: Optional[str] = Field(alias="uncertainty")
    usable_for_governing: bool = Field(alias="usable_for_governing")
    verification: Optional[Json[Any]] = Field(alias="verification")

class PublicRelationshipsInsert(TypedDict):
    conditions: NotRequired[Annotated[Json[Any], Field(alias="conditions")]]
    confidence: NotRequired[Annotated[Optional[float], Field(alias="confidence")]]
    details: NotRequired[Annotated[Json[Any], Field(alias="details")]]
    direction_verified: NotRequired[Annotated[Optional[str], Field(alias="direction_verified")]]
    doc_hash: NotRequired[Annotated[Optional[str], Field(alias="doc_hash")]]
    document_id: Annotated[uuid.UUID, Field(alias="document_id")]
    evidence_node_id: NotRequired[Annotated[Optional[uuid.UUID], Field(alias="evidence_node_id")]]
    evidence_quote: Annotated[str, Field(alias="evidence_quote")]
    evidence_status: Annotated[str, Field(alias="evidence_status")]
    evidence_sufficiency: NotRequired[Annotated[Optional[str], Field(alias="evidence_sufficiency")]]
    ingestion_run_id: Annotated[uuid.UUID, Field(alias="ingestion_run_id")]
    justification: NotRequired[Annotated[Optional[str], Field(alias="justification")]]
    location: NotRequired[Annotated[Optional[Json[Any]], Field(alias="location")]]
    quote_verified: Annotated[str, Field(alias="quote_verified")]
    reasoning_note: NotRequired[Annotated[Optional[str], Field(alias="reasoning_note")]]
    reasoning_verified: NotRequired[Annotated[Optional[str], Field(alias="reasoning_verified")]]
    relationship_id: Annotated[uuid.UUID, Field(alias="relationship_id")]
    review_status: NotRequired[Annotated[str, Field(alias="review_status")]]
    scope_verified: NotRequired[Annotated[Optional[str], Field(alias="scope_verified")]]
    source_document_id: Annotated[uuid.UUID, Field(alias="source_document_id")]
    source_edition: Annotated[str, Field(alias="source_edition")]
    source_id: Annotated[uuid.UUID, Field(alias="source_id")]
    source_kind: Annotated[str, Field(alias="source_kind")]
    source_owner: Annotated[str, Field(alias="source_owner")]
    status_reason: NotRequired[Annotated[Optional[str], Field(alias="status_reason")]]
    target_document_id: Annotated[uuid.UUID, Field(alias="target_document_id")]
    target_edition: Annotated[str, Field(alias="target_edition")]
    target_id: Annotated[uuid.UUID, Field(alias="target_id")]
    target_kind: Annotated[str, Field(alias="target_kind")]
    tenant_id: Annotated[str, Field(alias="tenant_id")]
    type: Annotated[str, Field(alias="type")]
    type_basis: Annotated[str, Field(alias="type_basis")]
    uncertainty: NotRequired[Annotated[Optional[str], Field(alias="uncertainty")]]
    usable_for_governing: Annotated[bool, Field(alias="usable_for_governing")]
    verification: NotRequired[Annotated[Optional[Json[Any]], Field(alias="verification")]]

class PublicRelationshipsUpdate(TypedDict):
    conditions: NotRequired[Annotated[Json[Any], Field(alias="conditions")]]
    confidence: NotRequired[Annotated[Optional[float], Field(alias="confidence")]]
    details: NotRequired[Annotated[Json[Any], Field(alias="details")]]
    direction_verified: NotRequired[Annotated[Optional[str], Field(alias="direction_verified")]]
    doc_hash: NotRequired[Annotated[Optional[str], Field(alias="doc_hash")]]
    document_id: NotRequired[Annotated[uuid.UUID, Field(alias="document_id")]]
    evidence_node_id: NotRequired[Annotated[Optional[uuid.UUID], Field(alias="evidence_node_id")]]
    evidence_quote: NotRequired[Annotated[str, Field(alias="evidence_quote")]]
    evidence_status: NotRequired[Annotated[str, Field(alias="evidence_status")]]
    evidence_sufficiency: NotRequired[Annotated[Optional[str], Field(alias="evidence_sufficiency")]]
    ingestion_run_id: NotRequired[Annotated[uuid.UUID, Field(alias="ingestion_run_id")]]
    justification: NotRequired[Annotated[Optional[str], Field(alias="justification")]]
    location: NotRequired[Annotated[Optional[Json[Any]], Field(alias="location")]]
    quote_verified: NotRequired[Annotated[str, Field(alias="quote_verified")]]
    reasoning_note: NotRequired[Annotated[Optional[str], Field(alias="reasoning_note")]]
    reasoning_verified: NotRequired[Annotated[Optional[str], Field(alias="reasoning_verified")]]
    relationship_id: NotRequired[Annotated[uuid.UUID, Field(alias="relationship_id")]]
    review_status: NotRequired[Annotated[str, Field(alias="review_status")]]
    scope_verified: NotRequired[Annotated[Optional[str], Field(alias="scope_verified")]]
    source_document_id: NotRequired[Annotated[uuid.UUID, Field(alias="source_document_id")]]
    source_edition: NotRequired[Annotated[str, Field(alias="source_edition")]]
    source_id: NotRequired[Annotated[uuid.UUID, Field(alias="source_id")]]
    source_kind: NotRequired[Annotated[str, Field(alias="source_kind")]]
    source_owner: NotRequired[Annotated[str, Field(alias="source_owner")]]
    status_reason: NotRequired[Annotated[Optional[str], Field(alias="status_reason")]]
    target_document_id: NotRequired[Annotated[uuid.UUID, Field(alias="target_document_id")]]
    target_edition: NotRequired[Annotated[str, Field(alias="target_edition")]]
    target_id: NotRequired[Annotated[uuid.UUID, Field(alias="target_id")]]
    target_kind: NotRequired[Annotated[str, Field(alias="target_kind")]]
    tenant_id: NotRequired[Annotated[str, Field(alias="tenant_id")]]
    type: NotRequired[Annotated[str, Field(alias="type")]]
    type_basis: NotRequired[Annotated[str, Field(alias="type_basis")]]
    uncertainty: NotRequired[Annotated[Optional[str], Field(alias="uncertainty")]]
    usable_for_governing: NotRequired[Annotated[bool, Field(alias="usable_for_governing")]]
    verification: NotRequired[Annotated[Optional[Json[Any]], Field(alias="verification")]]

class PublicApplicabilityRules(BaseModel):
    document_id: uuid.UUID = Field(alias="document_id")
    edition: str = Field(alias="edition")
    evidence_status: str = Field(alias="evidence_status")
    ingestion_run_id: uuid.UUID = Field(alias="ingestion_run_id")
    judgment_required: bool = Field(alias="judgment_required")
    kind: str = Field(alias="kind")
    logic_note: Optional[str] = Field(alias="logic_note")
    node_id: uuid.UUID = Field(alias="node_id")
    proposal_status: str = Field(alias="proposal_status")
    relationship_ids: Json[Any] = Field(alias="relationship_ids")
    rule_id: uuid.UUID = Field(alias="rule_id")
    rule_limit: Optional[Json[Any]] = Field(alias="rule_limit")
    source_owner: str = Field(alias="source_owner")
    tenant_id: str = Field(alias="tenant_id")
    tree: Json[Any] = Field(alias="tree")

class PublicApplicabilityRulesInsert(TypedDict):
    document_id: Annotated[uuid.UUID, Field(alias="document_id")]
    edition: Annotated[str, Field(alias="edition")]
    evidence_status: Annotated[str, Field(alias="evidence_status")]
    ingestion_run_id: Annotated[uuid.UUID, Field(alias="ingestion_run_id")]
    judgment_required: NotRequired[Annotated[bool, Field(alias="judgment_required")]]
    kind: Annotated[str, Field(alias="kind")]
    logic_note: NotRequired[Annotated[Optional[str], Field(alias="logic_note")]]
    node_id: Annotated[uuid.UUID, Field(alias="node_id")]
    proposal_status: NotRequired[Annotated[str, Field(alias="proposal_status")]]
    relationship_ids: Annotated[Json[Any], Field(alias="relationship_ids")]
    rule_id: Annotated[uuid.UUID, Field(alias="rule_id")]
    rule_limit: NotRequired[Annotated[Optional[Json[Any]], Field(alias="rule_limit")]]
    source_owner: Annotated[str, Field(alias="source_owner")]
    tenant_id: Annotated[str, Field(alias="tenant_id")]
    tree: Annotated[Json[Any], Field(alias="tree")]

class PublicApplicabilityRulesUpdate(TypedDict):
    document_id: NotRequired[Annotated[uuid.UUID, Field(alias="document_id")]]
    edition: NotRequired[Annotated[str, Field(alias="edition")]]
    evidence_status: NotRequired[Annotated[str, Field(alias="evidence_status")]]
    ingestion_run_id: NotRequired[Annotated[uuid.UUID, Field(alias="ingestion_run_id")]]
    judgment_required: NotRequired[Annotated[bool, Field(alias="judgment_required")]]
    kind: NotRequired[Annotated[str, Field(alias="kind")]]
    logic_note: NotRequired[Annotated[Optional[str], Field(alias="logic_note")]]
    node_id: NotRequired[Annotated[uuid.UUID, Field(alias="node_id")]]
    proposal_status: NotRequired[Annotated[str, Field(alias="proposal_status")]]
    relationship_ids: NotRequired[Annotated[Json[Any], Field(alias="relationship_ids")]]
    rule_id: NotRequired[Annotated[uuid.UUID, Field(alias="rule_id")]]
    rule_limit: NotRequired[Annotated[Optional[Json[Any]], Field(alias="rule_limit")]]
    source_owner: NotRequired[Annotated[str, Field(alias="source_owner")]]
    tenant_id: NotRequired[Annotated[str, Field(alias="tenant_id")]]
    tree: NotRequired[Annotated[Json[Any], Field(alias="tree")]]

class PublicDependencyChains(BaseModel):
    chain_id: uuid.UUID = Field(alias="chain_id")
    document_id: uuid.UUID = Field(alias="document_id")
    edition: str = Field(alias="edition")
    ingestion_run_id: uuid.UUID = Field(alias="ingestion_run_id")
    source_editions: Json[Any] = Field(alias="source_editions")
    source_owner: str = Field(alias="source_owner")
    start_node_id: uuid.UUID = Field(alias="start_node_id")
    steps: Json[Any] = Field(alias="steps")
    strength: str = Field(alias="strength")
    tenant_id: str = Field(alias="tenant_id")

class PublicDependencyChainsInsert(TypedDict):
    chain_id: Annotated[uuid.UUID, Field(alias="chain_id")]
    document_id: Annotated[uuid.UUID, Field(alias="document_id")]
    edition: Annotated[str, Field(alias="edition")]
    ingestion_run_id: Annotated[uuid.UUID, Field(alias="ingestion_run_id")]
    source_editions: Annotated[Json[Any], Field(alias="source_editions")]
    source_owner: Annotated[str, Field(alias="source_owner")]
    start_node_id: Annotated[uuid.UUID, Field(alias="start_node_id")]
    steps: Annotated[Json[Any], Field(alias="steps")]
    strength: Annotated[str, Field(alias="strength")]
    tenant_id: Annotated[str, Field(alias="tenant_id")]

class PublicDependencyChainsUpdate(TypedDict):
    chain_id: NotRequired[Annotated[uuid.UUID, Field(alias="chain_id")]]
    document_id: NotRequired[Annotated[uuid.UUID, Field(alias="document_id")]]
    edition: NotRequired[Annotated[str, Field(alias="edition")]]
    ingestion_run_id: NotRequired[Annotated[uuid.UUID, Field(alias="ingestion_run_id")]]
    source_editions: NotRequired[Annotated[Json[Any], Field(alias="source_editions")]]
    source_owner: NotRequired[Annotated[str, Field(alias="source_owner")]]
    start_node_id: NotRequired[Annotated[uuid.UUID, Field(alias="start_node_id")]]
    steps: NotRequired[Annotated[Json[Any], Field(alias="steps")]]
    strength: NotRequired[Annotated[str, Field(alias="strength")]]
    tenant_id: NotRequired[Annotated[str, Field(alias="tenant_id")]]

class PublicReviewEvents(BaseModel):
    created_at: datetime.datetime = Field(alias="created_at")
    detail: Json[Any] = Field(alias="detail")
    document_id: uuid.UUID = Field(alias="document_id")
    event_id: uuid.UUID = Field(alias="event_id")
    ingestion_run_id: uuid.UUID = Field(alias="ingestion_run_id")
    kind: str = Field(alias="kind")
    outcome: Optional[str] = Field(alias="outcome")
    reviewer: Optional[str] = Field(alias="reviewer")
    source_owner: str = Field(alias="source_owner")
    status: str = Field(alias="status")
    subject_id: str = Field(alias="subject_id")
    tenant_id: str = Field(alias="tenant_id")

class PublicReviewEventsInsert(TypedDict):
    created_at: NotRequired[Annotated[datetime.datetime, Field(alias="created_at")]]
    detail: Annotated[Json[Any], Field(alias="detail")]
    document_id: Annotated[uuid.UUID, Field(alias="document_id")]
    event_id: Annotated[uuid.UUID, Field(alias="event_id")]
    ingestion_run_id: Annotated[uuid.UUID, Field(alias="ingestion_run_id")]
    kind: Annotated[str, Field(alias="kind")]
    outcome: NotRequired[Annotated[Optional[str], Field(alias="outcome")]]
    reviewer: NotRequired[Annotated[Optional[str], Field(alias="reviewer")]]
    source_owner: Annotated[str, Field(alias="source_owner")]
    status: NotRequired[Annotated[str, Field(alias="status")]]
    subject_id: Annotated[str, Field(alias="subject_id")]
    tenant_id: Annotated[str, Field(alias="tenant_id")]

class PublicReviewEventsUpdate(TypedDict):
    created_at: NotRequired[Annotated[datetime.datetime, Field(alias="created_at")]]
    detail: NotRequired[Annotated[Json[Any], Field(alias="detail")]]
    document_id: NotRequired[Annotated[uuid.UUID, Field(alias="document_id")]]
    event_id: NotRequired[Annotated[uuid.UUID, Field(alias="event_id")]]
    ingestion_run_id: NotRequired[Annotated[uuid.UUID, Field(alias="ingestion_run_id")]]
    kind: NotRequired[Annotated[str, Field(alias="kind")]]
    outcome: NotRequired[Annotated[Optional[str], Field(alias="outcome")]]
    reviewer: NotRequired[Annotated[Optional[str], Field(alias="reviewer")]]
    source_owner: NotRequired[Annotated[str, Field(alias="source_owner")]]
    status: NotRequired[Annotated[str, Field(alias="status")]]
    subject_id: NotRequired[Annotated[str, Field(alias="subject_id")]]
    tenant_id: NotRequired[Annotated[str, Field(alias="tenant_id")]]
