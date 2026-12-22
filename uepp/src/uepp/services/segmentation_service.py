"""Cutting the document into nodes (steps 9 and 10). No regular expressions.

The planning model only says where each concept starts and ends, as line numbers (see concept_plan_service).
This module cuts the PDF's own lines at those numbers: a concept is one node, even when it runs over several
pages, and its text is the PDF's text untouched. A table drawn with ruling lines is one node too: its rows, its
footnotes and its later pages are all in it, and the whole table is kept as JSON (see text_service.table_json).
"""
from uepp.core.tracing import traceable
from uepp.schemas.ingestion import Char, Entry, Gap, Grid, Line, NodeDraft, Page, Plan, TableNote
from uepp.services.label_service import clean_label, heading_title
from uepp.services.text_service import text_of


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


def _join(lines: list[Line], cell: int = -1, part: int = -1) -> list[Char]:
    chars: list[Char] = []
    for line in lines:
        if chars:
            chars.append(Char("\n", chars[-1].bold, chars[-1].underline and line.chars[0].underline, cell, part))
        chars.extend(Char(c.c, c.bold, c.underline, cell, part) for c in line.chars)
    return chars


def _union(boxes) -> tuple[float, float, float, float]:
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))



class _Builder:
    def __init__(self, entries: list[Entry], notes: dict[int, TableNote]):
        self.entries = entries
        self.notes = notes                              # table entry -> its caption and note lines
        self.carved = {i for note in notes.values() for a, b in note.footnotes for i in range(a, b + 1)}
        self.tables: dict[str, NodeDraft] = {}          # table label -> its node, which later pages of it join
        self.nodes: list[NodeDraft] = []
        self.gaps: list[Gap] = []
        self.prefix: list[Entry] = []                   # heading lines of concepts that held nothing but a heading
        self.stack: list[tuple[int, str, str]] = []   # (level, number, title) of the open headings

    def add(self, kind: str, chars: list[Char], page: Page, bbox, **extra) -> NodeDraft:
        node = NodeDraft(
            kind=kind, chars=chars, pdf_page=page.pdf_page, bbox=bbox, printed_page=page.printed_page,
            revision_date=page.revision_date,
            section_number=extra.pop("section_number", None) or (self.stack[-1][1] if self.stack else None),
            section_path=[{"number": n, "title": t} for _, n, t in self.stack],
            ordinal=len(self.nodes), **extra,
        )
        self.nodes.append(node)
        return node

    def open_heading(self, plan: Plan, heading: str) -> None:
        """Make the concept's own heading the innermost open one."""
        number = plan.section
        if number.startswith("("):   # a sub-item printed as "(1)" belongs under the heading above it
            above = [n for level, n, _ in self.stack if level < plan.level and not n.endswith(")")]
            number = f"{above[-1]}{number}" if above else number
        title = heading_title(heading, plan.section)
        self.stack = [s for s in self.stack if s[0] < plan.level] + [(plan.level, number, title)]

    def concept(self, entries: list[Entry], plan: Plan | None, tables: dict[int, str],
                next_plan: Plan | None = None) -> None:
        # The notes under a table are cut out of the concept: they belong to the table, not to its statements.
        lines = [e for e in entries if isinstance(e.item, Line) and e.index not in self.carved]
        if plan and plan.section:
            heading = " ".join(" ".join(text_of(e.item.chars).split()) for e in lines[: plan.heading_lines])
            self.open_heading(plan, heading)
        # A concept that is only its heading ("Topic 11 – Organization and Functions") with a deeper concept right
        # under it is not a node of its own: its heading goes in front of that concept, which keeps both in its path.
        heading_only = (plan is not None and plan.heading_lines and 0 < len(lines) <= plan.heading_lines
                        and not any(isinstance(e.item, Grid) for e in entries)
                        and next_plan is not None and next_plan.level > plan.level)
        if heading_only:
            self.prefix += lines
            return
        own_heading = plan.heading_lines if plan else 0
        lines, carried, self.prefix = [*self.prefix, *lines], len(self.prefix), []
        if lines:
            first, last = lines[0], lines[-1]
            on_first = [e.item.bbox for e in lines if e.page is first.page]
            node = self.add("concept", _join([e.item for e in lines]), first.page, _union(on_first))
            node.pdf_page_end = last.page.pdf_page
            if carried + own_heading:
                node.heading_chars = len(_join([e.item for e in lines[: carried + own_heading]]))
        for entry in entries:
            if isinstance(entry.item, Grid):
                node = self.table(entry, clean_label(tables.get(entry.index, "")))
                self.footnotes(entry, node)

    def caption(self, entry: Entry) -> list[str]:
        note = self.notes.get(entry.index)
        line = self.entries[note.caption] if note and note.caption is not None else None
        text = " ".join(text_of(line.item.chars).split()) if line and isinstance(line.item, Line) else ""
        return [text] if text else []

    def footnotes(self, entry: Entry, node: NodeDraft) -> None:
        """The note lines under a table go into the table's node, each run of them as one footnote."""
        note = self.notes.get(entry.index)
        for first, last in note.footnotes if note else []:
            lines = [self.entries[i] for i in range(first, last + 1) if isinstance(self.entries[i].item, Line)]
            if lines:
                self.part(node, "footnote", [[e.item for e in lines]], lines[-1].page, cells_known=False)

    def part(self, node: NodeDraft, kind: str, cells: list[list[Line]], page: Page, *, cells_known: bool = True) -> None:
        """Add a header, a row or a footnote to a table node. Each part starts on a line of its own, a break that text
        repair keeps; the cells of a row are set apart by " | "."""
        index = len(node.table["parts"])
        node.table["parts"].append({"type": kind, "page": page.pdf_page})
        if page.pdf_page not in node.table["pages"]:
            node.table["pages"].append(page.pdf_page)
        node.pdf_page_end = max(node.pdf_page_end or node.pdf_page, page.pdf_page)
        chars = node.chars
        if chars:
            chars.append(Char("\n", part=-1, hard=True))
        written = False
        for column, lines in enumerate(cells):
            if not lines:
                continue
            cell = _join(lines, cell=column if cells_known else -1, part=index)
            # Spaces at the edges of a cell are not its text; the " | " between cells stays exact.
            while cell and cell[0].c.isspace():
                cell.pop(0)
            while cell and cell[-1].c.isspace():
                cell.pop()
            if not cell:
                continue
            if written:
                chars += [Char(" ", part=index), Char("|", part=index), Char(" ", part=index)]
            chars += cell
            written = True

    def table(self, entry: Entry, label: str) -> NodeDraft:
        """The table's node. A table that goes on under the same number on a later page joins the node it started."""
        grid, page = entry.item, entry.page
        label = label or None
        n_cols = len(grid.rows[0])
        first = [" ".join(text_of(l.chars).strip() for l in cell) for cell in grid.rows[0]]
        node = self.tables.get(label) if label else None
        if node is not None and node.table["columns"] == n_cols:
            # The header printed again on the new page is not a row; a page without it starts with rows.
            body_start = 1 if first == node.table["header"] else 0
            new = False
        else:
            caption = self.caption(entry)
            node = self.add("table", [], page, grid.bbox, table_label=label,
                            header_context=[*caption, *[h for h in first if h]])
            node.table = {"label": label, "caption": caption[0] if caption else None, "pages": [page.pdf_page],
                          "columns": n_cols, "header": first, "parts": []}
            if any(first):
                self.part(node, "header", grid.rows[0], page)
            body_start, new = 1, True
            if label:
                self.tables[label] = node
        carried: list[list[Line]] = [[] for _ in range(n_cols)]
        rows = 0
        for r in range(body_start, len(grid.rows)):
            cells = []
            for c in range(n_cols):
                lines = grid.rows[r][c]
                # An empty or row-merged first column continues the value above it.
                if not lines and (c in grid.spanned[r] or c == 0):
                    lines = carried[c]
                carried[c] = lines
                cells.append(lines)
            if any(cells):
                self.part(node, "row", cells, page)
                rows += 1
        if new and not rows:
            self.gaps.append(Gap("2", "detect_structure", "incomplete_table",
                                 f"p{page.pdf_page}:{label or round(grid.bbox[1])}", "table has no data rows"))
        elif new and not label:
            self.gaps.append(Gap("2", "detect_structure", "table_without_label",
                                 f"p{page.pdf_page}:{round(grid.bbox[1])}", "no caption named this table"))
        return node


def spans_of(plans: list[Plan], total: int) -> tuple[list[tuple[int, int, Plan | None]], list[Gap]]:
    """Every entry in exactly one span: the planned concepts, and unplanned stretches between them."""
    spans: list[tuple[int, int, Plan | None]] = []
    gaps: list[Gap] = []
    cursor = 0
    for i, plan in enumerate(plans):
        if plan.start < cursor:
            continue   # starts inside the span before it; the check on the answer should have caught this
        if plan.start > cursor:
            spans.append((cursor, plan.start - 1, None))
        following = plans[i + 1].start if i + 1 < len(plans) else total
        end = following - 1
        if plan.end is not None:
            if plan.start <= plan.end < following:
                end = plan.end
            else:
                gaps.append(Gap("2", "plan_concepts", "concept_end_mismatch", f"entry:{plan.start}",
                                f"the model ended the concept at line {plan.end}, but the next concept starts at "
                                f"line {following}; it was cut before the next one"))
        spans.append((plan.start, end, plan))
        cursor = end + 1
    if cursor < total:
        spans.append((cursor, total - 1, None))
    return spans, gaps


@traceable
def build_nodes(entries: list[Entry], plans: list[Plan], tables: dict[int, str],
                notes: dict[int, TableNote] | None = None, *,
                merge_headings: bool = True) -> tuple[list[NodeDraft], list[Gap]]:
    builder = _Builder(entries, notes or {})
    spans, gaps = spans_of(plans, len(entries))
    builder.gaps.extend(gaps)
    covered = 0
    for i, (start, end, plan) in enumerate(spans):
        chunk = entries[start : end + 1]
        covered += len(chunk)
        following = spans[i + 1][2] if merge_headings and i + 1 < len(spans) else None
        builder.concept(chunk, plan, tables, following)
        lines = sum(isinstance(e.item, Line) and e.index not in builder.carved for e in chunk)
        if plan is None and lines:
            builder.gaps.append(Gap("2", "plan_concepts", "lines_between_concepts", f"entry:{start}",
                                    f"{lines} line(s) on page {chunk[0].page.pdf_page} belong to no planned concept"))
    if covered != len(entries):   # a line went missing or was counted twice: never save a damaged result
        raise RuntimeError(f"cutting lost track of lines: {covered} cut, {len(entries)} read")
    return builder.nodes, builder.gaps


def possible_text_tables(pages: list[Page], config: dict) -> list[Gap]:
    """Stretches of rows set out in columns with no ruling lines. They are read as plain text in the concept, not as a
    table, so each one is reported for a person to look at. Ruled tables are not lines of the page, so never count."""
    gaps: list[Gap] = []
    columns, rows_needed, step = config["min_columns"], config["min_rows"], config["row_height"]
    for page in pages:
        rows: dict[int, int] = {}
        for line in page.lines:
            key = round(line.baseline / step)
            rows[key] = rows.get(key, 0) + 1
        wide = sorted(k for k, pieces in rows.items() if pieces >= columns)
        run: list[int] = []
        for key in [*wide, None]:
            if run and (key is None or (key - run[-1]) * step > config["max_row_gap"]):
                if len(run) >= rows_needed:
                    gaps.append(Gap("2", "detect_structure", "table_without_ruling", f"p{page.pdf_page}:{run[0]}",
                                    f"{len(run)} rows of side-by-side text on page {page.pdf_page} look like a table "
                                    "without ruling lines; read as plain text"))
                run = []
            if key is not None:
                run.append(key)
    return gaps
