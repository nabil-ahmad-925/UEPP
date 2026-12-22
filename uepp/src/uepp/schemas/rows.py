"""Rows built in code and validated before they reach the database."""
from pydantic import BaseModel, ConfigDict

from uepp.schemas.enums import AuthorityStatus, ClassBasis, ClassStatus, ExtractionMethod, NodeKind


class _DocumentRow(BaseModel):
    """Columns shared by rows derived from a document. The tenant is added by the repository."""

    # extra="forbid": a misspelled key fails. use_enum_values: the dumped row holds plain strings.
    model_config = ConfigDict(extra="forbid", use_enum_values=True)

    source_owner: str
    ingestion_run_id: str
    document_id: str
    edition: str


class PageRow(_DocumentRow):
    """A document_pages row."""

    page_id: str
    pdf_page: int
    printed_page: str | None
    revision_date: str | None
    raw_text: str
    extraction_method: ExtractionMethod


class SourceNodeRow(_DocumentRow):
    """A source_nodes row."""

    node_id: str
    doc_hash: str
    ordinal: int
    kind: NodeKind
    pdf_page: int
    page_end: int | None = None    # the last page of a node that runs over several pages
    heading_end: int = 0           # where the concept's own heading ends in clean_text; its rules start after it
    printed_page: str | None
    bbox: list[float]
    section_number: str | None
    section_path: list[dict]
    table_label: str | None
    header_context: list[str]
    footnote_ids: list[str]
    cells: list[dict]
    table_json: dict | None = None   # a table node: label, caption, pages, header, rows and footnotes
    raw_text: str
    clean_text: str
    formatting: list[dict]
    revision_date: str | None
    modal_words: list[dict]
    explicit_references: list[dict]
    role: str | None = None
    # Filled in once all nodes of a section are known.
    section_text_hash: str = ""
    analysis_level: str = ""
    row_key: str | None = None


class RepairRow(_DocumentRow):
    """A repair_log row."""

    repair_id: str
    node_id: str
    seq: int
    repair_type: str
    start_pos: int
    end_pos: int
    before_text: str
    after_text: str


class ClauseRow(_DocumentRow):
    """A requirement_clauses row. proposal_status is left to the database default."""

    clause_id: str
    node_id: str
    ordinal: int
    clause_text: str
    start_pos: int
    end_pos: int
    is_bold: bool
    is_underlined: bool
    modal_word: str | None
    requirement_class: str | None
    class_basis: ClassBasis | None
    class_source: str | None
    class_status: ClassStatus
    unresolved_reason: str | None
    matched_row_node_id: str | None
    matched_table: str | None
    matched_index: str | None
    matched_subject: str | None
    matched_method: dict | None


class AuthorityModelRow(_DocumentRow):
    """An authority_models row."""

    authority_model_id: str
    methods: list[dict]
    order_of_use: list[str]
    evidence_types: list[str]
    cross_check: dict
    status: AuthorityStatus
    unresolved_reason: str | None
