"""Stage inputs and outputs. No logic."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Char:
    c: str
    bold: bool = False
    underline: bool = False
    cell: int = -1
    part: int = -1        # in a table node: which of its parts (header, a row, a footnote) the character is in
    hard: bool = False    # a break between table parts that text repair must keep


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
    pdf_page_end: int | None = None   # the page a node that runs over several pages ends on
    heading_chars: int = 0            # how many of its characters are the concept's own heading
    table: dict | None = None         # a whole table: label, caption, pages and its parts, in the order of its text


@dataclass
class Gap:
    stage: str
    step: str
    kind: str
    subject_id: str
    detail: str


@dataclass
class Entry:
    """One line of body text, or one whole table, in reading order across the document."""

    index: int
    page: Page
    item: "Line | Grid"
    text: str          # what the planning model sees


@dataclass
class Plan:
    """One concept: a span of entries, with the heading facts the model read."""

    start: int
    end: int | None    # None: the model said the concept goes on; it then ends before the next one
    section: str
    level: int
    heading_lines: int


@dataclass
class TableNote:
    """What the model said about one table besides its number: where its caption is and which lines are its notes."""

    caption: int | None
    footnotes: list[tuple[int, int]]
