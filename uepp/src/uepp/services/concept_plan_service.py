"""Lines for the concept planner, and the planner's answers back as spans of lines. No regular expressions.

The model is shown the lines of one page and answers with line numbers only. Everything else here is code:
numbering the lines, checking labels, and turning the answers of all pages into one ordered list of concepts.
"""
from uepp.schemas.ingestion import Entry, Grid, Page, Plan, TableNote
from uepp.services.segmentation_service import reading_order
from uepp.services.text_service import text_of

TABLE_MARK = "[TABLE]"


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def _row_text(grid: Grid) -> str:
    cells = [" ".join(text_of(line.chars).split()) for cell in grid.rows[0] for line in cell[:1]]
    return " | ".join(c for c in cells if c)


def planning_entries(pages: list[Page], config: dict) -> list[Entry]:
    """Every line and table of the pages that make nodes, in reading order. Their numbers run across pages."""
    limit = config["max_line_chars"]
    entries: list[Entry] = []
    for page in pages:
        for item in reading_order(page):
            if isinstance(item, Grid):
                text = f"{TABLE_MARK} {_clip(_row_text(item), limit)}".rstrip()
            else:
                text = _clip(" ".join(text_of(item.chars).split()), limit)
                if not text:
                    continue
            entries.append(Entry(len(entries), page, item, text))
    return entries


def page_payloads(entries: list[Entry], config: dict) -> tuple[list[dict], dict[str, int]]:
    """One question per page, and the entry number each page starts at (to turn answers back into global numbers)."""
    payloads: list[dict] = []
    offsets: dict[str, int] = {}
    before_count, after_count = config["before_lines"], config["after_lines"]
    first = 0
    while first < len(entries):
        page = entries[first].page
        last = first
        while last + 1 < len(entries) and entries[last + 1].page is page:
            last += 1
        count = last - first + 1
        after = entries[last + 1 : last + 1 + after_count]
        page_id = f"p{page.pdf_page}"
        offsets[page_id] = first
        payloads.append({
            "page_id": page_id,
            "pdf_page": page.pdf_page,
            "before": "\n".join(e.text for e in entries[max(0, first - before_count) : first]),
            "lines": "\n".join(f"[{i}] {e.text}" for i, e in enumerate(entries[first : last + 1])),
            "after": "\n".join(f"[{count + i}] {e.text}" for i, e in enumerate(after)),
            "line_count": count,
            "after_count": len(after),
        })
        first = last + 1
    return payloads, offsets


def line_numbers(payload: dict) -> dict[int, str]:
    """number -> text, read back from the numbered lines of a payload."""
    found: dict[int, str] = {}
    for block in (payload["lines"], payload["after"]):
        for line in block.split("\n"):
            if line.startswith("[") and "]" in line:
                number, _, text = line[1:].partition("]")
                if number.isdigit():
                    found[int(number)] = text.strip()
    return found


def spans_from_answers(results: list, offsets: dict[str, int]) -> tuple[list[Plan], dict[int, str]]:
    """All pages' answers as one list of concepts in document order, and the table labels by entry number."""
    plans: list[Plan] = []
    tables: dict[int, str] = {}
    for result in results:
        base = offsets[result.input["page_id"]]
        for concept in result.output.concepts:
            plans.append(Plan(base + concept.start, None if concept.end < 0 else base + concept.end,
                              concept.section.strip(), concept.level, concept.heading_lines))
        for table in result.output.tables:
            tables[base + table.line] = table.label.strip()
    return sorted(plans, key=lambda p: p.start), tables


def table_notes(results: list, offsets: dict[str, int], *, captions: bool = True,
                footnotes: bool = True) -> dict[int, TableNote]:
    """table entry number -> its caption line and note lines, as entry numbers. Empty when both are switched off."""
    notes: dict[int, TableNote] = {}
    for result in results:
        base = offsets[result.input["page_id"]]
        for table in result.output.tables:
            caption = base + table.caption_line if captions and table.caption_line >= 0 else None
            ranges = [(base + n.start, base + n.end) for n in table.footnotes] if footnotes else []
            if caption is not None or ranges:
                notes[base + table.line] = TableNote(caption, ranges)
    return notes
