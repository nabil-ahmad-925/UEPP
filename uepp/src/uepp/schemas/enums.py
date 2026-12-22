"""Fixed string values used in the code."""
from enum import StrEnum


class EditionStatus(StrEnum):
    UNRESOLVED = "UNRESOLVED"  # stored in documents.edition when no edition or date is found


class Visibility(StrEnum):
    PUBLIC = "public"
    PRIVATE = "private"


class RunStatus(StrEnum):
    """The values of ingestion_runs.status; keep in step with the CHECK in the migration."""

    REGISTERED = "registered"
    RUNNING = "running"
    FAILED = "failed"
    COMPLETE = "complete"


class Step(StrEnum):
    """Values of processing_gaps.step."""

    DETECT_EDITION_AND_DATE = "detect_edition_and_date"
    EXTRACT_PAGE_DATES = "extract_page_dates"
    EXTRACT_PAGES_READING_ORDER = "extract_pages_reading_order"
    DISCOVER_AUTHORITY_MODEL = "discover_authority_model"
    CHECK_AUTHORITY_MODEL = "check_authority_model"


class GapKind(StrEnum):
    """Values of processing_gaps.kind."""

    MISSING_EDITION_OR_DATE = "missing_edition_or_date"
    PAGE_WITHOUT_DATE = "page_without_date"
    PAGE_DATE_INHERITED = "page_date_inherited"   # a date taken from the pages around it; check it if it matters
    PAGE_WITHOUT_TEXT = "page_without_text"
    PAGES_SKIPPED = "pages_skipped"
    CONCEPT_END_MISMATCH = "concept_end_mismatch"       # the model's end line did not fit the next concept
    LINES_BETWEEN_CONCEPTS = "lines_between_concepts"   # lines no planned concept holds; saved as their own node
    TABLE_WITHOUT_LABEL = "table_without_label"
    TABLE_WITHOUT_RULING = "table_without_ruling"       # rows in columns with no ruling lines; read as plain text
    AUTHORITY_MODEL_UNRESOLVED = "authority_model_unresolved"
    AUTHORITY_CROSS_CHECK_FAILED = "authority_cross_check_failed"


class NodeKind(StrEnum):
    """The values of source_nodes.kind; keep in step with the CHECK in the migration."""

    HEADING = "heading"
    PARAGRAPH = "paragraph"
    LIST_ITEM = "list_item"
    TABLE_CAPTION = "table_caption"
    TABLE_ROW = "table_row"
    FOOTNOTE = "footnote"
    CONCEPT = "concept"     # one concept as the planning model marked it; may run over several pages
    TABLE = "table"         # one whole table with its rows and footnotes; the table itself is in table_json


class ExtractionMethod(StrEnum):
    PYMUPDF_TEXT_LAYER = "pymupdf_text_layer"
    NONE = "none"


class AuthorityStatus(StrEnum):
    RESOLVED = "RESOLVED"
    UNRESOLVED = "UNRESOLVED"


class ClassStatus(StrEnum):
    """The values of requirement_clauses.class_status; keep in step with the CHECK in the migration."""

    SOURCE_DEFINED = "SOURCE_DEFINED"
    EVIDENCE_SUPPORTED_INFERENCE = "EVIDENCE_SUPPORTED_INFERENCE"
    DISCOVERY_CANDIDATE = "DISCOVERY_CANDIDATE"
    UNRESOLVED = "UNRESOLVED"


class ClassBasis(StrEnum):
    TABLE_LISTING = "table_listing"
    DEFINING_WORD = "defining_word"
    FORMATTING = "formatting"


class Stage(StrEnum):
    """Ingestion stages, in the order they run."""

    REGISTER = "1"
    SEGMENT = "2"
    CONCEPTS = "3a"
    TAG = "3b"
    QUEUE = "3c"
    PAIRS = "4"
    RELATIONSHIPS = "5"
    FINALIZE = "6"
