from types import SimpleNamespace

from tests.fixtures.pdfs import Writer, manual
from uepp.config.settings import AppConfig
from uepp.ingestion.stages.stage2_segment import build_repair_rows
from uepp.schemas.ingestion import Char
from uepp.services.pdf_service import extract_pages
from uepp.services.segmentation_service import build_nodes
from uepp.services.text_service import (
    explicit_references, modal_words, repair_text, replay, split_clauses, text_of,
)

CONFIG = AppConfig().ingestion


def segment(pdf):
    pages = extract_pages(pdf, CONFIG)
    nodes, gaps = build_nodes(pages, CONFIG)
    return pages, nodes, gaps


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
    bold = find(nodes, "design speed for local")
    underlined = find(nodes, "Freeway ramps should")
    assert all(c.bold and not c.underline for c in bold.chars)
    assert all(c.underline and not c.bold for c in underlined.chars)
    plain = find(nodes, "Designers should")
    assert not any(c.bold or c.underline for c in plain.chars)


def test_structure_tables_and_footnotes():
    _, nodes, gaps = segment(manual())
    row = find(nodes, "Local Facilities (1)", "table_row")
    assert row.table_label == "9.1A" and row.header_context == ["Index", "Subject"]
    footnote = find(nodes, "Applies to new construction", "footnote")
    assert footnote.ordinal in row.footnote_ordinals
    underlined_row = find(nodes, "Freeways ramps", "table_row")
    assert underlined_row.table_label == "9.1B"
    assert any(c.underline for c in underlined_row.chars)
    assert find(nodes, "design speed for local").section_number == "203.1(1)"
    assert not [g for g in gaps if g.kind == "incomplete_table"]


def test_row_merged_index_cell_is_carried_down():
    w = Writer()
    w.table("1.1", ["Index", "Subject"], [[("203.1", {}), ("First", {})], [("", {}), ("Second", {})]])
    _, nodes, _ = segment(w.bytes())
    rows = [text_of(n.chars) for n in nodes if n.kind == "table_row"]
    assert rows == ["203.1 | First", "203.1 | Second"]


def test_caption_without_rows_is_a_gap():
    w = Writer()
    w.text("Table 7.1", bold=True)
    _, _, gaps = segment(w.bytes())
    assert [g.kind for g in gaps] == ["incomplete_table"]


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


def test_running_header_below_the_fixed_zone_does_not_reset_the_section():
    pages, nodes, _ = segment(_pages_with_running_header(header=True))
    assert not [n for n in nodes if "Running Title" in text_of(n.chars)]
    assert all("Running Title" in " ".join(p.margin_lines) for p in pages)
    assert [n.section_number for n in nodes if "Body text" in text_of(n.chars)] == ["1-1.1"] * 4


def test_text_that_does_not_repeat_stays_in_the_body():
    pages, nodes, _ = segment(_pages_with_running_header(header=False))
    assert len([n for n in nodes if "Body text" in text_of(n.chars)]) == 4
    assert not any("Body text" in " ".join(p.margin_lines) for p in pages)


def test_unnumbered_and_wrapped_headings_are_headings():
    writer = Writer()
    writer.text("1-1.2 Application of Plan Preparation", bold=True)
    writer.text("Standards", bold=True, gap=12)
    writer.text("The plans follow these rules.", gap=30)
    writer.text("Master Design File", bold=True, gap=30)
    writer.text("It holds the design.", gap=30)
    writer.text("All local facilities shall be", bold=True, gap=30)
    writer.text("designed for the posted speed.", bold=True, gap=12)
    _, nodes, _ = segment(writer.bytes())
    headings = [" ".join(text_of(n.chars).split()) for n in nodes if n.kind == "heading"]
    assert headings == ["1-1.2 Application of Plan Preparation Standards", "Master Design File"]
    body = find(nodes, "It holds the design")
    assert body.section_number == "1-1.2"
    assert body.section_path[-1]["title"] == "Application of Plan Preparation Standards"
    assert find(nodes, "local facilities", "paragraph")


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
