"""One class per database table, for SQLAlchemy.

The SQL files in migrations/ create the tables and hold the constraints. These classes describe the columns so that
queries can use real names. When a migration adds or changes a column, change it here too.
"""
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import REAL, DateTime, Text, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

UUID = Uuid(as_uuid=False)          # ids are plain strings in Python
JSON = JSONB(none_as_null=True)     # None is stored as SQL NULL, not as the JSON value null
TIME = DateTime(timezone=True)


class Base(DeclarativeBase):
    type_annotation_map = {str: Text}


class TenantRow:
    """The columns every table has."""

    tenant_id: Mapped[str]
    source_owner: Mapped[str]
    ingestion_run_id: Mapped[str] = mapped_column(UUID)


# --- documents and runs ---

class Document(TenantRow, Base):
    __tablename__ = "documents"

    document_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    title: Mapped[str]
    short_name: Mapped[str | None]
    file_name: Mapped[str]
    storage_path: Mapped[str]
    sha256: Mapped[str]
    edition: Mapped[str]
    edition_date: Mapped[str | None]
    supersedes_document_id: Mapped[str | None] = mapped_column(UUID)
    created_at: Mapped[datetime] = mapped_column(TIME, server_default=func.now())


class IngestionRun(TenantRow, Base):
    __tablename__ = "ingestion_runs"

    run_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    document_id: Mapped[str] = mapped_column(UUID)
    status: Mapped[str]
    stage_done: Mapped[str | None]
    failed_stage: Mapped[str | None]
    error: Mapped[str | None]
    claim_token: Mapped[str | None]
    full_sections: Mapped[list | None] = mapped_column(JSON)
    started_at: Mapped[datetime | None] = mapped_column(TIME)
    finished_at: Mapped[datetime | None] = mapped_column(TIME)
    created_at: Mapped[datetime] = mapped_column(TIME, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TIME, server_default=func.now())


class ProcessingGap(TenantRow, Base):
    __tablename__ = "processing_gaps"

    gap_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    document_id: Mapped[str] = mapped_column(UUID)
    stage: Mapped[str]
    step: Mapped[str]
    kind: Mapped[str]
    subject_id: Mapped[str]
    detail: Mapped[str]


class RegressionRun(Base):
    __tablename__ = "regression_runs"

    regression_run_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    tenant_id: Mapped[str]
    source_owner: Mapped[str]
    ingestion_run_id: Mapped[str | None] = mapped_column(UUID)
    test_id: Mapped[str]
    input: Mapped[dict] = mapped_column(JSON)
    expected: Mapped[dict] = mapped_column(JSON)
    actual: Mapped[dict] = mapped_column(JSON)
    passed: Mapped[bool]
    missing_items: Mapped[list] = mapped_column(JSON)
    wrong_items: Mapped[list] = mapped_column(JSON)
    evidence: Mapped[dict | None] = mapped_column(JSON)
    unresolved_issue: Mapped[str | None]
    run_at: Mapped[datetime] = mapped_column(TIME, server_default=func.now())


# --- pages, nodes and clauses ---

class DocumentPage(TenantRow, Base):
    __tablename__ = "document_pages"

    page_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    document_id: Mapped[str] = mapped_column(UUID)
    edition: Mapped[str]
    pdf_page: Mapped[int]
    printed_page: Mapped[str | None]
    revision_date: Mapped[str | None]
    raw_text: Mapped[str]
    extraction_method: Mapped[str]


class SourceNode(TenantRow, Base):
    __tablename__ = "source_nodes"

    node_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    document_id: Mapped[str] = mapped_column(UUID)
    edition: Mapped[str]
    doc_hash: Mapped[str]
    section_text_hash: Mapped[str]
    analysis_level: Mapped[str]
    ordinal: Mapped[int]
    kind: Mapped[str]
    pdf_page: Mapped[int]
    page_end: Mapped[int | None]
    heading_end: Mapped[int]
    printed_page: Mapped[str | None]
    bbox: Mapped[list] = mapped_column(JSON)
    section_number: Mapped[str | None]
    section_path: Mapped[list] = mapped_column(JSON)
    table_label: Mapped[str | None]
    row_key: Mapped[str | None]
    header_context: Mapped[list] = mapped_column(JSON)
    footnote_ids: Mapped[list] = mapped_column(JSON)
    cells: Mapped[list] = mapped_column(JSON)
    table_json: Mapped[dict | None] = mapped_column(JSON)
    raw_text: Mapped[str]
    clean_text: Mapped[str]
    formatting: Mapped[list] = mapped_column(JSON)
    revision_date: Mapped[str | None]
    modal_words: Mapped[list] = mapped_column(JSON)
    explicit_references: Mapped[list] = mapped_column(JSON)
    role: Mapped[str | None]
    embedding: Mapped[list[float] | None] = mapped_column(Vector())
    embedding_model: Mapped[str | None]
    bm25_synced_at: Mapped[datetime | None] = mapped_column(TIME)


class RepairLog(TenantRow, Base):
    __tablename__ = "repair_log"

    repair_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    node_id: Mapped[str] = mapped_column(UUID)
    document_id: Mapped[str] = mapped_column(UUID)
    edition: Mapped[str]
    seq: Mapped[int]
    repair_type: Mapped[str]
    start_pos: Mapped[int]
    end_pos: Mapped[int]
    before_text: Mapped[str]
    after_text: Mapped[str]


class RequirementClause(TenantRow, Base):
    __tablename__ = "requirement_clauses"

    clause_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    node_id: Mapped[str] = mapped_column(UUID)
    document_id: Mapped[str] = mapped_column(UUID)
    edition: Mapped[str]
    ordinal: Mapped[int]
    clause_text: Mapped[str]
    start_pos: Mapped[int]
    end_pos: Mapped[int]
    is_bold: Mapped[bool]
    is_underlined: Mapped[bool]
    modal_word: Mapped[str | None]
    requirement_class: Mapped[str | None]
    class_basis: Mapped[str | None]
    class_source: Mapped[str | None]
    class_status: Mapped[str]
    unresolved_reason: Mapped[str | None]
    matched_row_node_id: Mapped[str | None] = mapped_column(UUID)
    matched_table: Mapped[str | None]
    matched_index: Mapped[str | None]
    matched_subject: Mapped[str | None]
    matched_method: Mapped[dict | None] = mapped_column(JSON)
    proposal_status: Mapped[str] = mapped_column(Text, server_default="AI_PROPOSED")
    compliance_decision: Mapped[str | None]


class AuthorityModel(TenantRow, Base):
    __tablename__ = "authority_models"

    authority_model_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    document_id: Mapped[str] = mapped_column(UUID)
    edition: Mapped[str]
    methods: Mapped[list] = mapped_column(JSON)
    order_of_use: Mapped[list] = mapped_column(JSON)
    evidence_types: Mapped[list] = mapped_column(JSON)
    cross_check: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str]
    unresolved_reason: Mapped[str | None]


# --- concepts ---

class Concept(TenantRow, Base):
    __tablename__ = "concepts"

    concept_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    canonical_name: Mapped[str]
    normalized_name: Mapped[str]
    description: Mapped[str | None]
    properties: Mapped[list] = mapped_column(JSON)
    uncertainty: Mapped[str | None]
    public_concept_id: Mapped[str | None] = mapped_column(UUID)


class ConceptAlias(TenantRow, Base):
    __tablename__ = "concept_aliases"

    alias_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    concept_id: Mapped[str] = mapped_column(UUID)
    alias: Mapped[str]
    normalized_alias: Mapped[str]
    node_id: Mapped[str] = mapped_column(UUID)
    document_id: Mapped[str] = mapped_column(UUID)
    quote: Mapped[str]
    review_status: Mapped[str] = mapped_column(Text, server_default="unreviewed")


class ConceptEvidence(TenantRow, Base):
    __tablename__ = "concept_evidence"

    evidence_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    concept_id: Mapped[str] = mapped_column(UUID)
    alias_id: Mapped[str | None] = mapped_column(UUID)
    node_id: Mapped[str] = mapped_column(UUID)
    document_id: Mapped[str] = mapped_column(UUID)
    edition: Mapped[str]
    doc_hash: Mapped[str]
    location: Mapped[dict] = mapped_column(JSON)
    quote: Mapped[str]
    reason: Mapped[str]


class NodeConcept(TenantRow, Base):
    __tablename__ = "node_concepts"

    node_concept_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    node_id: Mapped[str] = mapped_column(UUID)
    concept_id: Mapped[str] = mapped_column(UUID)
    document_id: Mapped[str] = mapped_column(UUID)
    edition: Mapped[str]
    origin: Mapped[str]


class ReviewEvent(TenantRow, Base):
    __tablename__ = "review_events"

    event_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    document_id: Mapped[str] = mapped_column(UUID)
    kind: Mapped[str]
    subject_id: Mapped[str]
    detail: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(Text, server_default="open")
    reviewer: Mapped[str | None]
    outcome: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(TIME, server_default=func.now())


# --- pairs, relationships, rules and chains ---

class CandidatePair(TenantRow, Base):
    __tablename__ = "candidate_pairs"

    pair_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    document_id: Mapped[str] = mapped_column(UUID)
    source_node_id: Mapped[str] = mapped_column(UUID)
    target_node_id: Mapped[str] = mapped_column(UUID)
    signals: Mapped[dict] = mapped_column(JSON)
    score: Mapped[float] = mapped_column(REAL)
    status: Mapped[str]
    based_on_unreviewed_concepts: Mapped[bool]
    drop_reason: Mapped[str | None]


class Relationship(TenantRow, Base):
    __tablename__ = "relationships"

    relationship_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    document_id: Mapped[str] = mapped_column(UUID)
    source_kind: Mapped[str]
    source_id: Mapped[str] = mapped_column(UUID)
    target_kind: Mapped[str]
    target_id: Mapped[str] = mapped_column(UUID)
    source_document_id: Mapped[str] = mapped_column(UUID)
    source_edition: Mapped[str]
    target_document_id: Mapped[str] = mapped_column(UUID)
    target_edition: Mapped[str]
    type: Mapped[str]
    evidence_node_id: Mapped[str | None] = mapped_column(UUID)
    evidence_quote: Mapped[str]
    doc_hash: Mapped[str | None]
    location: Mapped[dict | None] = mapped_column(JSON)
    conditions: Mapped[list] = mapped_column(JSON)
    uncertainty: Mapped[str | None]
    confidence: Mapped[float | None] = mapped_column(REAL)
    type_basis: Mapped[str]
    verification: Mapped[dict | None] = mapped_column(JSON)
    evidence_status: Mapped[str]
    status_reason: Mapped[str | None]
    usable_for_governing: Mapped[bool]
    justification: Mapped[str | None]
    quote_verified: Mapped[str]
    reasoning_verified: Mapped[str | None]
    reasoning_note: Mapped[str | None]
    direction_verified: Mapped[str | None]
    scope_verified: Mapped[str | None]
    evidence_sufficiency: Mapped[str | None]
    review_status: Mapped[str] = mapped_column(Text, server_default="unreviewed")
    details: Mapped[dict] = mapped_column(JSON)


class ApplicabilityRule(TenantRow, Base):
    __tablename__ = "applicability_rules"

    rule_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    node_id: Mapped[str] = mapped_column(UUID)
    document_id: Mapped[str] = mapped_column(UUID)
    edition: Mapped[str]
    relationship_ids: Mapped[list] = mapped_column(JSON)
    kind: Mapped[str]
    tree: Mapped[dict] = mapped_column(JSON)
    rule_limit: Mapped[dict | None] = mapped_column(JSON)
    logic_note: Mapped[str | None]
    judgment_required: Mapped[bool]
    evidence_status: Mapped[str]
    proposal_status: Mapped[str] = mapped_column(Text, server_default="AI_PROPOSED")


class DependencyChain(TenantRow, Base):
    __tablename__ = "dependency_chains"

    chain_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    document_id: Mapped[str] = mapped_column(UUID)
    edition: Mapped[str]
    start_node_id: Mapped[str] = mapped_column(UUID)
    steps: Mapped[list] = mapped_column(JSON)
    source_editions: Mapped[list] = mapped_column(JSON)
    strength: Mapped[str]


class ConceptPlan(TenantRow, Base):
    __tablename__ = "concept_plans"

    plan_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    document_id: Mapped[str] = mapped_column(UUID)
    page_id: Mapped[str]
    question_hash: Mapped[str]
    answer: Mapped[dict] = mapped_column(JSON)


class AIAnswer(Base):
    """A valid AI answer, reused for exactly the same question (see ingestion/answer_cache.py)."""
    __tablename__ = "ai_answer_cache"

    cache_key: Mapped[str] = mapped_column(primary_key=True)
    tenant_id: Mapped[str]
    document_id: Mapped[str] = mapped_column(UUID)
    step: Mapped[str]
    model: Mapped[str]
    answer: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(TIME, server_default=func.now())
