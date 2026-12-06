"""Stage inputs and outputs. No logic."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Char:
    c: str
    bold: bool = False
    underline: bool = False
    cell: int = -1


@dataclass
class Line:
    chars: list[Char]
    bbox: tuple[float, float, float, float]
    baseline: float
    size: float


@dataclass
class Page:
    pdf_page: int
    width: float
    height: float
    lines: list[Line]                                       # body lines outside tables, reading order not applied
    margin_lines: list[str] = field(default_factory=list)   # header and footer text
    tables: list["Grid"] = field(default_factory=list)
    printed_page: str | None = None
    revision_date: str | None = None
    raw_text: str = ""


@dataclass
class Grid:
    bbox: tuple[float, float, float, float]
    rows: list[list[list[Line]]]    # rows x columns x lines
    spanned: list[set[int]]         # per row: columns whose value is carried from the row above


@dataclass
class NodeDraft:
    kind: str
    chars: list[Char]
    pdf_page: int
    bbox: tuple[float, float, float, float]
    printed_page: str | None = None
    revision_date: str | None = None
    section_number: str | None = None
    section_path: list[dict] = field(default_factory=list)
    table_label: str | None = None
    header_context: list[str] = field(default_factory=list)
    cell_headers: dict[int, str] = field(default_factory=dict)
    footnote_ordinals: list[int] = field(default_factory=list)
    ordinal: int = 0


@dataclass
class Gap:
    stage: str
    step: str
    kind: str
    subject_id: str
    detail: str
