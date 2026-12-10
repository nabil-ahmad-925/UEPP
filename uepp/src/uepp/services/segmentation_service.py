"""Reading order, structure detection and source node building (steps 9 and 10)."""
import re
from collections import Counter

from uepp.core.tracing import traceable
from uepp.patterns import LABEL
from uepp.schemas.ingestion import Char, Gap, Grid, Line, NodeDraft, Page
from uepp.services.quotes import normalize_label
from uepp.services.text_service import text_of

_HEADING = re.compile(
    r"^(?:(?:Chapter|Section|Topic|Index|Article)\s+)?(?P<number>\d{1,4}(?:[.\-]\d{1,4})*(?:\([A-Za-z0-9]+\))*)\.?\s+(?P<title>\S.*)$"
)
_SUBHEADING = re.compile(r"^\((?P<mark>\d{1,2}|[a-z])\)\s+(?P<title>\S.*)$")
_NOT_A_TITLE_END = re.compile(r"[.!?;:,]\W*$")
_ITEM = re.compile(r"^(?:[•●▪■◦]|–\s|-\s|\((?:\d{1,2}|[a-zA-Z]|[ivx]+)\)\s|\d{1,2}\.\s|[a-z]\)\s)")
_CAPTION = re.compile(rf"^Table\s+(?P<label>{LABEL})(?P<rest>.*)$")
_FOOTNOTE = re.compile(r"^(?P<marker>\(\d{1,2}\)|\*{1,3}|\d{1,2}/|Notes?:)\s*")
_TEXT_ROW = re.compile(r"^(?P<index>\d{1,4}(?:\.\d{1,4})+(?:\([A-Za-z0-9]+\))*)\s+(?P<rest>\S.*)$")


def reading_order(page: Page) -> list[Line | Grid]:
    """Two-column pages read left column then right, between full-width items."""
    items: list = [*page.lines, *page.tables]
    middle, margin = page.width / 2, page.width * 0.02

    def side(item) -> str:
        if item.bbox[2] <= middle + margin:
            return "left"
        return "right" if item.bbox[0] >= middle - margin else "full"

    sides = [side(i) for i in items]
    if sides.count("left") < 3 or sides.count("right") < 3 or sides.count("full") > len(items) / 2:
        return sorted(items, key=lambda i: (round(i.bbox[1]), i.bbox[0]))
    ordered, band = [], []

    def flush():
        ordered.extend(sorted(band, key=lambda i: (side(i) != "left", i.bbox[1], i.bbox[0])))
        band.clear()

    for item in sorted(items, key=lambda i: (i.bbox[1], i.bbox[0])):
        if side(item) == "full":
            flush()
            ordered.append(item)
        else:
            band.append(item)
    flush()
    return ordered


def _join(lines: list[Line], cell: int = -1) -> list[Char]:
    chars: list[Char] = []
    for line in lines:
        if chars:
            chars.append(Char("\n", chars[-1].bold, chars[-1].underline and line.chars[0].underline, cell))
        chars.extend(Char(c.c, c.bold, c.underline, cell) for c in line.chars)
    return chars


def _union(boxes) -> tuple[float, float, float, float]:
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def _mostly_bold(chars: list[Char]) -> bool:
    visible = [c for c in chars if not c.c.isspace()]
    return bool(visible) and sum(c.bold for c in visible) / len(visible) > 0.9


class _Builder:
    def __init__(self, config: dict):
        self.layout = config["layout"]
        self.modals = config["modal_words"]
        self.nodes: list[NodeDraft] = []
        self.gaps: list[Gap] = []
        self.stack: list[tuple[int, str, str]] = []   # (depth, number, title)
        self.item_number: str | None = None
        self.paragraph: list[Line] = []
        self.kind = "paragraph"
        self.page: Page
        self.caption: str | None = None
        self.caption_has_rows = True
        self.text_table: list[str] | None = None      # header lines while reading an unruled table
        self.table_rows: list[NodeDraft] = []         # rows of the latest table, awaiting footnotes
        self.table_bottom = 0.0
        self.headers: dict[str, list[str]] = {}
        self.numbered_heading: NodeDraft | None = None

    def add(self, kind: str, chars: list[Char], bbox, **extra) -> NodeDraft:
        node = NodeDraft(
            kind=kind, chars=chars, pdf_page=self.page.pdf_page, bbox=bbox,
            printed_page=self.page.printed_page, revision_date=self.page.revision_date,
            section_number=extra.pop("section_number", None) or self.item_number
            or (self.stack[-1][1] if self.stack else None),
            section_path=[{"number": n, "title": t} for _, n, t in self.stack],
            ordinal=len(self.nodes), **extra,
        )
        self.nodes.append(node)
        return node

    def flush(self) -> None:
        if not self.paragraph:
            return
        chars = _join(self.paragraph)
        bbox = _union([l.bbox for l in self.paragraph])
        if self.kind == "paragraph" and self._is_title(chars):
            if not self._continue_heading(chars, bbox, self.paragraph[0].size):
                self.add("heading", chars, bbox)
        else:
            node = self.add(self.kind, chars, bbox)
            if self.kind == "footnote":
                self._attach_footnote(node, text_of(chars))
        self.paragraph, self.kind = [], "paragraph"

    def _is_title(self, chars: list[Char]) -> bool:
        """A short all-bold block that is not a sentence: a heading without a section number.

        The whole block is judged, so the first line of a wrapped bold requirement never counts.
        """
        text = " ".join(text_of(chars).split())
        return (_mostly_bold(chars) and len(text) <= self.layout["heading_max_chars"]
                and any(c.isalpha() for c in text) and not _NOT_A_TITLE_END.search(text)
                and not any(re.search(rf"(?i)\b{re.escape(m)}\b", text) for m in self.modals))

    def _continue_heading(self, chars: list[Char], bbox, size: float) -> bool:
        """Join the second line of a numbered heading that wraps onto two lines."""
        heading = self.numbered_heading
        if not heading or not self.nodes or self.nodes[-1] is not heading or heading.pdf_page != self.page.pdf_page:
            return False
        if not -size < bbox[1] - heading.bbox[3] <= self.layout["paragraph_gap_ratio"] * size:
            return False
        heading.chars = [*heading.chars, Char("\n", True, chars[0].underline, -1), *chars]
        heading.bbox = _union([heading.bbox, bbox])
        depth, number, title = self.stack[-1]
        title = f"{title} {' '.join(text_of(chars).split())}"
        self.stack[-1] = (depth, number, title)
        heading.section_path = [*heading.section_path[:-1], {"number": number, "title": title}]
        return True

    def _attach_footnote(self, footnote: NodeDraft, text: str) -> None:
        match = _FOOTNOTE.match(text)
        marker = match["marker"] if match else ""
        footnote.table_label = self.table_rows[0].table_label if self.table_rows else None
        referencing = [r for r in self.table_rows
                       if marker and not marker.startswith("Note") and marker in text_of(r.chars)]
        for row in referencing or self.table_rows:
            row.footnote_ordinals.append(footnote.ordinal)

    def heading(self, line: Line, text: str) -> bool:
        if len(text) > self.layout["heading_max_chars"] or text.endswith((";", ",")):
            return False
        if not _mostly_bold(line.chars) or any(re.search(rf"(?i)\b{re.escape(m)}\b", text) for m in self.modals):
            return False
        if match := _HEADING.match(text):
            number = match["number"]
            depth = 1 + number.count(".") + number.count("-") + number.count("(")
            title = match["title"]
        elif (match := _SUBHEADING.match(text)) and self.stack:
            base_depth = next((d for d, n, _ in reversed(self.stack) if not n.endswith(")")), 1)
            level = 1 if match["mark"].isdigit() else 2
            depth = base_depth + level
            parent = next((n for d, n, _ in reversed(self.stack) if d < depth), "")
            number, title = f"{parent}({match['mark']})", match["title"]
        else:
            return False
        self.flush()
        self._close_caption()
        self.caption, self.item_number, self.table_rows, self.text_table = None, None, [], None
        self.stack = [s for s in self.stack if s[0] < depth] + [(depth, number, title.rstrip("."))]
        self.numbered_heading = self.add("heading", list(line.chars), line.bbox, section_number=number)
        return True

    def table(self, grid: Grid) -> None:
        self.flush()
        label = self.caption
        n_cols = len(grid.rows[0])
        first = [" ".join(text_of(l.chars).strip() for l in cell) for cell in grid.rows[0]]
        continued = label and self.headers.get(label)
        if continued and first != self.headers[label]:
            header, body_start = self.headers[label], 0
        else:
            header, body_start = first, 1
        if label:
            self.headers[label] = header
        carried: list[list[Line]] = [[] for _ in range(n_cols)]
        self.table_rows = []
        for r in range(body_start, len(grid.rows)):
            cells = []
            for c in range(n_cols):
                lines = grid.rows[r][c]
                # An empty or row-merged first column continues the value above it.
                if not lines and (c in grid.spanned[r] or c == 0):
                    lines = carried[c]
                carried[c] = lines
                cells.append(lines)
            if not any(cells):
                continue
            chars: list[Char] = []
            for c, lines in enumerate(cells):
                if not lines:
                    continue
                if chars:
                    chars += [Char(" "), Char("|"), Char(" ")]
                chars += _join(lines, cell=c)
            own = [l.bbox for lines in grid.rows[r] for l in lines] or [grid.bbox]
            self.table_rows.append(self.add(
                "table_row", chars, _union(own), table_label=label, header_context=[h for h in header if h],
                cell_headers={c: h for c, h in enumerate(header)},
            ))
        if not self.table_rows:
            self.gaps.append(Gap("2", "detect_structure", "incomplete_table",
                                 f"p{self.page.pdf_page}:{label or round(grid.bbox[1])}",
                                 "table has no data rows"))
        self.table_bottom, self.caption_has_rows, self.text_table = grid.bbox[3], True, None


    def text_row(self, line: Line, text: str) -> bool:
        """Rows of a captioned table drawn without ruling lines."""
        if self.text_table is None:
            return False
        if self.caption_has_rows and line.bbox[1] - self.table_bottom > 2 * line.size:
            self.text_table = None  # a vertical break ends the table
            return False
        if match := _TEXT_ROW.match(text):
            self.flush()
            split = match.start("rest")
            lead = len(text_of(line.chars)) - len(text_of(line.chars).lstrip())
            chars = ([Char(c.c, c.bold, c.underline, 0) for c in line.chars[lead : lead + len(match["index"])]]
                     + [Char(" "), Char("|"), Char(" ")]
                     + [Char(c.c, c.bold, c.underline, 1) for c in line.chars[lead + split :]])
            if not self.caption_has_rows:
                self.table_rows = []
                self.gaps.append(Gap("2", "detect_structure", "table_from_text_layout",
                                     f"p{self.page.pdf_page}:{self.caption}",
                                     "unruled table read from text layout; check columns"))
            self.table_rows.append(self.add("table_row", chars, line.bbox, table_label=self.caption,
                                            header_context=list(self.text_table)))
            self.caption_has_rows, self.table_bottom = True, line.bbox[3]
            return True
        if not self.caption_has_rows:
            if len(self.text_table) < 3:
                self.text_table.append(text)
                return True
            self.text_table = None
            return False
        previous = self.table_rows[-1]
        if line.bbox[0] > previous.bbox[0] + 10 and line.bbox[1] - previous.bbox[3] < line.size:
            previous.chars += [Char("\n", cell=1)] + [Char(c.c, c.bold, c.underline, 1) for c in line.chars]
            previous.bbox = _union([previous.bbox, line.bbox])
            self.table_bottom = line.bbox[3]
            return True
        self.text_table = None
        return False

    def line(self, line: Line, body_size: float) -> None:
        text = text_of(line.chars).strip()
        if match := _CAPTION.match(text):
            rest = match["rest"].strip()
            # A sentence that merely starts with "Table X" is body text, not a caption.
            if len(text) <= self.layout["heading_max_chars"] and not rest.endswith(".") and not rest[:1].islower():
                self.flush()
                self._close_caption()
                self.caption = normalize_label(match["label"])
                self.caption_has_rows, self.text_table, self.table_rows = False, [], []
                self.add("table_caption", list(line.chars), line.bbox, table_label=self.caption)
                return
        near_table = self.table_rows and line.bbox[1] - self.table_bottom <= self.layout["footnote_max_gap"]
        footnote = _FOOTNOTE.match(text)
        if near_table and footnote and (self.kind == "footnote" or line.bbox[1] >= self.table_bottom - 2):
            self.flush()
            self.kind, self.paragraph, self.text_table = "footnote", [line], None
            self.table_bottom = line.bbox[3]
            return
        if self.text_row(line, text):
            return
        if self.heading(line, text):
            return
        previous = self.paragraph[-1] if self.paragraph else None
        item = _ITEM.match(text)
        small = footnote and line.size < body_size - 0.5
        new = (previous is None or item or small
               or line.bbox[1] - previous.bbox[3] > self.layout["paragraph_gap_ratio"] * line.size
               or line.bbox[1] < previous.bbox[1] - line.size)
        if new:
            self.flush()
            self.paragraph = [line]
            if small:
                self.kind = "footnote"
            elif item:
                self.kind = "list_item"
                marker = _SUBHEADING.match(text)
                if marker and marker["mark"].isdigit() and self.stack:
                    base = self.stack[-1][1]
                    self.item_number = base if base.endswith(f"({marker['mark']})") else f"{base}({marker['mark']})"
        else:
            self.paragraph.append(line)
            if self.kind == "footnote":
                self.table_bottom = line.bbox[3]

    def _close_caption(self) -> None:
        if self.caption and not self.caption_has_rows:
            self.gaps.append(Gap("2", "detect_structure", "incomplete_table", self.caption,
                                 "table caption found but no rows could be read"))


@traceable
def build_nodes(pages: list[Page], config: dict) -> tuple[list[NodeDraft], list[Gap]]:
    builder = _Builder(config)
    sizes = Counter(round(l.size, 1) for p in pages for l in p.lines for _ in l.chars)
    body_size = sizes.most_common(1)[0][0] if sizes else 10.0
    for page in pages:
        builder.page, builder.table_bottom = page, 0.0
        for item in reading_order(page):
            if isinstance(item, Grid):
                builder.table(item)
            else:
                builder.line(item, body_size)
        builder.flush()
    builder._close_caption()
    return builder.nodes, builder.gaps
