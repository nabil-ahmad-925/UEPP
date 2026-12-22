from types import SimpleNamespace

from tests.fixtures.fakes import planned
from tests.fixtures.pdfs import Writer, manual
from uepp.config.settings import AppConfig
from uepp.ingestion.stages.stage2_segment import build_repair_rows
from uepp.schemas.ingestion import Char
from uepp.services.pdf_service import extract_pages
from uepp.services.segmentation_service import build_nodes
from uepp.services.text_service import (
    explicit_references, modal_words, repair_text, replay, split_clauses, table_json, text_of,
)

CONFIG = AppConfig().ingestion


def segment(pdf, planner=None):
    pages = extract_pages(pdf, CONFIG)
    nodes, gaps = build_nodes(*(planned(pages, CONFIG, planner) if planner else planned(pages, CONFIG)))
    return pages, nodes, gaps


def chars_of(node, fragment):
    """The styled characters of one sentence inside a node."""
    text = text_of(node.chars)
    start = text.index(fragment)
    return node.chars[start : start + len(fragment)]


def table_of(node):
    """The node's cleaned text and its table as JSON, as stage 2 saves them."""
    cleaned, log = repair_text(node.chars, CONFIG["repairs"])
    assert replay(text_of(node.chars), log) == text_of(cleaned)
    return text_of(cleaned), table_json(cleaned, node.table)


def find(nodes, fragment, kind=None):
    return next(n for n in nodes if fragment in text_of(n.chars) and (kind is None or n.kind == kind))


def test_repairs_replay_exactly():
    raw = "  The ﬁnal de-\nsign  is set­\nting.\n"
    cleaned, log = repair_text([Char(c) for c in raw], CONFIG["repairs"])
    assert text_of(cleaned) == "The final design is setting."
    assert replay(raw, log) == text_of(cleaned)


def test_real_hyphens_are_kept():
    cleaned, _ = repair_text([Char(c) for c in "a two-lane road, Index 2-3.5"], CONFIG["repairs"])
    assert text_of(cleaned) == "a two-lane road, Index 2-3.5"


def test_modal_words_longest_first():
    found = modal_words("It shall  not be used; it is to be removed.", CONFIG["modal_words"])
    assert [m["word"] for m in found] == ["shall not", "is to be"]


def test_references_are_only_what_is_written():
    refs = explicit_references("See 203.4 and Tables 82.1A, 82.1B, and 82.1C. The value 3.5 applies.")
    assert [(r["kind"], r["label"]) for r in refs] == [
        ("section", "203.4"), ("table", "82.1A"), ("table", "82.1B"), ("table", "82.1C")]


def test_clause_split_ignores_decimals_and_abbreviations():
    text = "Use Index 203.4 here, e.g. Curves. A second sentence follows."
    assert [text[a:b] for a, b in split_clauses(text)] == [
        "Use Index 203.4 here, e.g. Curves.", "A second sentence follows."]


def test_formatting_dates_and_page_numbers():
    pages, nodes, _ = segment(manual())
    assert [p.printed_page for p in pages] == ["100-1", "100-2", "100-3"]
    assert [p.revision_date for p in pages] == ["January 2024", "January 2024", None]
    bold = chars_of(find(nodes, "design speed for local"), "The design speed for local facilities shall be 30 mph.")
    underlined = chars_of(find(nodes, "Freeway ramps should"), "Freeway ramps should use a design speed of 50 mph.")
    assert all(c.bold and not c.underline for c in bold)
    assert all(c.underline and not c.bold for c in underlined)
    plain = chars_of(find(nodes, "Designers should"), "Designers should see Index 203.1 for stopping sight distance.")
    assert not any(c.bold or c.underline for c in plain)


def test_a_concept_is_one_node_even_over_three_pages():
    _, nodes, _ = segment(manual())
    concept = find(nodes, "Superelevation transitions should")
    assert concept.kind == "concept" and concept.section_number == "203.4"
    assert (concept.pdf_page, concept.pdf_page_end) == (1, 3)
    # The footnote on page 2 and the line on page 3 are part of the concept: no node ends at a page break.
    assert "Applies to new construction only." in text_of(concept.chars)
    assert "This page has text and carries no revision date." in text_of(concept.chars)


def test_structure_and_tables():
    _, nodes, gaps = segment(manual())
    # Each table is one node; its rows are lines of its text and entries of its JSON.
    first = find(nodes, "Local Facilities (1)", "table")
    assert first.table_label == "9.1A" and first.header_context == ["Index", "Subject"]
    text, table = table_of(first)
    assert text == "Index | Subject\n203.1 | Local Facilities (1)\n203.4 | Superelevation for curves"
    assert table["label"] == "9.1A" and table["header"] == ["Index", "Subject"] and table["pages"] == [2]
    assert [r["cells"] for r in table["rows"]] == [["203.1", "Local Facilities (1)"], ["203.4", "Superelevation for curves"]]
    assert all(text[r["start"] : r["end"]] == " | ".join(r["cells"]) for r in table["rows"])
    second = find(nodes, "Freeways ramps", "table")
    assert second.table_label == "9.1B" and second is not first
    assert any(c.underline for c in chars_of(second, "Freeways ramps"))
    assert find(nodes, "design speed for local").section_number == "203.1(1)"
    assert [n.section_number for n in nodes if n.kind == "table"] == ["203.4"] * 2
    assert not [n for n in nodes if n.kind in ("table_row", "footnote")]
    assert not [g for g in gaps if g.kind == "incomplete_table"]


def test_lines_before_the_first_concept_are_kept_and_reported():
    _, nodes, gaps = segment(manual())
    front = find(nodes, "Sample Design Manual, Seventh Edition")
    assert front.kind == "concept" and front.section_number is None and "Boldface text marks" in text_of(front.chars)
    assert [g.kind for g in gaps if g.kind == "lines_between_concepts"] == ["lines_between_concepts"]


def test_row_merged_index_cell_is_carried_down():
    w = Writer()
    w.table("1.1", ["Index", "Subject"], [[("203.1", {}), ("First", {})], [("", {}), ("Second", {})]])
    _, nodes, _ = segment(w.bytes())
    [node] = [n for n in nodes if n.kind == "table"]
    assert [r["cells"] for r in table_of(node)[1]["rows"]] == [["203.1", "First"], ["203.1", "Second"]]


def test_a_table_that_goes_on_to_the_next_page_is_one_node():
    w = Writer()
    w.text("1.1 Speeds", gap=20)
    w.table("1.1", ["Index", "Subject"], [[("101.1", {}), ("Design speed", {})]])
    w.new_page()
    w.table("1.1", ["Index", "Subject"], [[("101.2", {}), ("Ramps", {})], [("101.3", {}), ("Local", {})]])
    _, nodes, _ = segment(w.bytes())
    [node] = [n for n in nodes if n.kind == "table"]
    text, table = table_of(node)
    assert (node.pdf_page, node.pdf_page_end) == (1, 2) and table["pages"] == [1, 2]
    # The header printed again on page 2 is not a row.
    assert [r["cells"][0] for r in table["rows"]] == ["101.1", "101.2", "101.3"]
    assert [r["page"] for r in table["rows"]] == [1, 2, 2]
    assert text.split("\n") == ["Index | Subject", "101.1 | Design speed", "101.2 | Ramps", "101.3 | Local"]


def test_repair_joins_lines_inside_a_cell_but_keeps_the_break_between_rows():
    row = lambda text, part: [Char(c, cell=0, part=part) for c in text]
    raw = [*row("Design speed of a de-\nsign  road\nnow", 0), Char("\n", hard=True), *row("Ramps", 1)]
    cleaned, log = repair_text(raw, CONFIG["repairs"])
    assert text_of(cleaned) == "Design speed of a design road now\nRamps"
    assert replay(text_of(raw), log) == text_of(cleaned)
    table = table_json(cleaned, {"label": "1", "caption": None, "pages": [1], "columns": 1, "header": [""],
                                 "parts": [{"type": "row", "page": 1}, {"type": "row", "page": 1}]})
    assert [r["cells"] for r in table["rows"]] == [["Design speed of a design road now"], ["Ramps"]]


def _pages_with_running_header(header: bool) -> bytes:
    """A heading on page 1, then plain paragraphs on later pages. The header sits below the fixed zone."""
    writer = Writer()
    for number in range(1, 5):
        if number > 1:
            writer.new_page()
        if header:
            writer.page.insert_text((72, 80), f"Chapter {number} Running Title", fontsize=9)
        if number == 1:
            writer.text("1-1.1 Purpose", bold=True)
        writer.text(f"Body text about {['alpha', 'bravo', 'charlie', 'delta'][number - 1]} only.")
    return writer.bytes()


def test_running_header_below_the_fixed_zone_stays_out_of_the_text():
    pages, nodes, _ = segment(_pages_with_running_header(header=True))
    assert not [n for n in nodes if "Running Title" in text_of(n.chars)]
    assert all("Running Title" in " ".join(p.margin_lines) for p in pages)
    [concept] = [n for n in nodes if "Body text" in text_of(n.chars)]
    assert concept.section_number == "1-1.1" and (concept.pdf_page, concept.pdf_page_end) == (1, 4)
    assert text_of(concept.chars).count("Body text") == 4


def test_text_that_does_not_repeat_stays_in_the_body():
    pages, nodes, _ = segment(_pages_with_running_header(header=False))
    assert sum(text_of(n.chars).count("Body text") for n in nodes) == 4
    assert not any("Body text" in " ".join(p.margin_lines) for p in pages)


def test_a_wrapped_heading_and_an_unnumbered_one_come_from_the_plan():
    writer = Writer()
    writer.text("1-1.2 Application of Plan Preparation", bold=True)
    writer.text("Standards", bold=True, gap=12)
    writer.text("The plans follow these rules.", gap=30)
    writer.text("Master Design File", bold=True, gap=30)
    writer.text("It holds the design.", gap=30)

    def plan(payload):
        return {"page_id": payload["page_id"], "tables": [], "concepts": [
            {"start": 0, "end": 2, "section": "1-1.2", "level": 2, "heading_lines": 2},
            {"start": 3, "end": 4, "section": "", "level": 2, "heading_lines": 1}]}

    _, nodes, gaps = segment(writer.bytes(), plan)
    first, second = nodes
    assert " ".join(text_of(first.chars).split()).startswith("1-1.2 Application of Plan Preparation Standards")
    assert first.section_path[-1]["title"] == "Application of Plan Preparation Standards"
    assert second.section_number == "1-1.2" and text_of(second.chars).startswith("Master Design File")
    assert not gaps


def test_a_hyphen_that_belongs_to_the_word_survives_a_line_break():
    enabled = AppConfig().ingestion["repairs"]
    for raw, expected in (("A face-to-\nface meeting", "A face-to-face meeting"),
                          ("See Section 2-\n1.2 of this", "See Section 2-1.2 of this"),
                          ("the require-\nment", "the requirement")):
        chars, log = repair_text([Char(c) for c in raw], enabled)
        assert text_of(chars) == expected
        assert replay(raw, log) == expected


def test_repair_rows_hold_no_nul_and_still_replay():
    raw = "Design\x00 speed"
    _, log = repair_text([Char(c) for c in raw], CONFIG["repairs"])
    document = {"source_owner": "o", "ingestion_run_id": "r", "document_id": "d", "edition": "e"}
    rows = build_repair_rows(SimpleNamespace(document=document), "n", log)

    assert not any("\x00" in row["before_text"] + row["after_text"] for row in rows)
    assert replay(raw.replace("\x00", " "), rows) == "Design speed"
