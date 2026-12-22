"""The model marks where concepts start and end; code checks the answer and cuts the lines."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.fixtures.fakes import plan_page, plan_page_with_notes, planned
from tests.fixtures.pdfs import Writer, manual
from uepp.config.settings import AppConfig
from uepp.ingestion.chains import plan_concepts
from uepp.ingestion.chains.base import InvalidOutput
from uepp.schemas.ingestion import Plan
from uepp.schemas.llm.plan_concepts import PageConceptsOutput
from uepp.services.concept_plan_service import page_payloads, planning_entries
from uepp.services.label_service import clean_label, heading_title, label_at
from uepp.services.page_text_service import find_date, page_date, printed_page
from uepp.services.pdf_service import extract_pages
from uepp.services.segmentation_service import build_nodes, spans_of
from uepp.services.text_service import repair_text, table_json, text_of

CONFIG = AppConfig().ingestion


def payload_of(pdf):
    pages = extract_pages(pdf, CONFIG)
    payloads, _ = page_payloads(planning_entries(pages, CONFIG["planner"]), CONFIG["planner"])
    return payloads


def answer(payload, **changes):
    return PageConceptsOutput.model_validate({**plan_page(payload), **changes})


def test_the_scripted_answer_for_the_sample_manual_passes_the_checks():
    for payload in payload_of(manual()):
        plan_concepts.STEP.validate(payload, answer(payload))


@pytest.mark.parametrize("change, message", [
    ({"concepts": [{"start": 99, "end": -1, "section": "", "level": 2, "heading_lines": 0}]}, "not a line"),
    ({"concepts": [{"start": 4, "end": 2, "section": "", "level": 2, "heading_lines": 0}]}, "must be -1 or between"),
    ({"concepts": [{"start": 1, "end": 3, "section": "", "level": 2, "heading_lines": 0},
                   {"start": 2, "end": 4, "section": "", "level": 2, "heading_lines": 0}]}, "overlaps"),
    ({"concepts": [{"start": 1, "end": -1, "section": "", "level": 2, "heading_lines": 0},
                   {"start": 3, "end": -1, "section": "", "level": 2, "heading_lines": 0}]}, "goes on past"),
    ({"concepts": [{"start": 4, "end": 5, "section": "7.7", "level": 2, "heading_lines": 1}]}, "is not in its heading"),
    ({"tables": [{"line": 0, "label": "1", "caption_line": -1, "footnotes": []}]}, "tables must list exactly"),
])
def test_a_bad_answer_is_rejected_with_a_reason(change, message):
    payload = payload_of(manual())[0]
    with pytest.raises(InvalidOutput, match=message):
        plan_concepts.STEP.validate(payload, answer(payload, **change))


def test_labels_are_found_as_words_of_their_own():
    assert label_at("1-1.2 Application", "1-1.2") == 0
    assert label_at("SECTION 1-1 GENERAL", "1-1") == 8
    assert label_at("1-1.2 Application", "1-1") is None       # part of a longer number
    assert label_at("Section 2.5. Scales", "2.5") == 8         # a closing period is punctuation
    assert label_at("(1) Local Facilities.", "(1)") == 0
    assert label_at("(21)Flexible Pavement. Pavements", "(21)") == 0     # no space after the bracket (HDM page 72)
    assert label_at("203.1(21) Title", "(21)") == 5
    assert label_at("(121) Title", "(21)") is None
    assert label_at("see 12.1 and 1", "1") == 13
    assert heading_title("203.1 Design Speed", "203.1") == "Design Speed"
    assert heading_title("(1) Local Facilities.", "(1)") == "Local Facilities"
    assert clean_label(" Table 9.1a ") == "9.1A"


def test_dates_and_page_numbers_without_patterns():
    assert page_date(["Updated - Plans", "January 2008"]) == "January 2008"
    assert page_date(["Printed March 5, 2021 here"]) == "March 5, 2021"
    assert page_date(["3/5/21"]) == "3/5/21" and page_date(["2021-03-05"]) == "2021-03-05"
    assert page_date(["Version 2, May be changed", "Mayor 2020"]) is None
    assert find_date("on June 12") is None
    assert printed_page(["Page 12"]) == "12" and printed_page(["page 2-3"]) == "2-3"
    assert printed_page(["100-1", "January 2024"]) == "100-1"
    assert printed_page(["January 2024"]) is None            # a date is not a page number
    assert printed_page(["  7 "]) == "7" and printed_page(["Chapter 12345"]) is None


def test_an_end_that_does_not_fit_the_next_concept_is_reported_and_cut_before_it():
    plans = [Plan(0, 9, "1", 2, 1), Plan(3, None, "2", 2, 1)]
    spans, gaps = spans_of(plans, 6)
    assert [(a, b) for a, b, _ in spans] == [(0, 2), (3, 5)]
    assert [g.kind for g in gaps] == ["concept_end_mismatch"]


def test_lines_a_concept_leaves_out_become_their_own_node_not_lost():
    plans = [Plan(0, 1, "1", 2, 1), Plan(4, None, "2", 2, 1)]
    spans, gaps = spans_of(plans, 6)
    assert [(a, b, p is None) for a, b, p in spans] == [(0, 1, False), (2, 3, True), (4, 5, False)]


def test_a_concept_that_the_model_ends_early_leaves_the_rest_as_a_reported_node():
    writer = Writer()
    for text in ("1.1 Alpha", "first body", "second body", "1.2 Beta", "third body"):
        writer.text(text, gap=20)
    pages = extract_pages(writer.bytes(), CONFIG)
    entries, plans, tables, notes = planned(pages, CONFIG)
    early = [Plan(plans[0].start, plans[0].start + 1, "1.1", 2, 1), plans[1]]
    nodes, gaps = build_nodes(entries, early, tables, notes)
    assert [text_of(n.chars).replace("\n", " ") for n in nodes] == [
        "1.1 Alpha first body", "second body", "1.2 Beta third body"]
    assert [g.kind for g in gaps] == ["lines_between_concepts"]
    assert nodes[1].section_number == "1.1"      # it stays under the heading it followed


def test_code_that_cuts_nodes_uses_no_regular_expressions():
    root = Path(__file__).resolve().parents[2] / "src" / "uepp"
    for name in ("services/segmentation_service.py", "services/concept_plan_service.py", "services/label_service.py",
                 "services/page_text_service.py", "services/pdf_service.py", "services/skip_service.py",
                 "ingestion/chains/plan_concepts.py"):
        source = (root / name).read_text()
        assert "import re\n" not in source and "from re " not in source and "re.compile" not in source, name


def test_the_question_for_a_page_carries_numbered_lines_and_the_next_pages_start():
    first, second, _third = payload_of(manual())
    assert first["lines"].startswith("[0] ") and first["before"] == ""
    assert first["after"].startswith(f"[{first['line_count']}] ")
    assert second["before"] and second["lines"].split("\n")[1].startswith("[1] [TABLE]")
    assert SimpleNamespace(**first).page_id == "p1"


def second_page():
    return payload_of(manual())[1]      # Table 9.1A, a note, Table 9.1B


def test_the_scripted_answer_with_notes_passes_the_checks():
    payload = second_page()
    answer_ = PageConceptsOutput.model_validate(plan_page_with_notes(payload))
    plan_concepts.STEP.validate(payload, answer_)
    [first, second] = answer_.tables
    assert (first.caption_line, first.footnotes[0].start) == (0, 2) and second.caption_line == 3


@pytest.mark.parametrize("change, message", [
    ({"caption_line": 1}, "caption_line 1 must be"),                                # the [TABLE] line itself
    ({"caption_line": 99}, "caption_line 99 must be"),
    ({"footnotes": [{"start": 0, "end": 0}]}, "must follow the table"),             # above the table
    ({"footnotes": [{"start": 2, "end": 99}]}, "must follow the table"),
    ({"footnotes": [{"start": 2, "end": 4}]}, "cannot hold a table"),
])
def test_bad_caption_and_note_lines_are_rejected(change, message):
    payload = second_page()
    plan = plan_page_with_notes(payload)
    plan["tables"][0] = {**plan["tables"][0], **change}
    with pytest.raises(InvalidOutput, match=message):
        plan_concepts.STEP.validate(payload, PageConceptsOutput.model_validate(plan))


def test_a_tables_notes_go_into_the_table_node_linked_to_the_rows_that_carry_the_mark():
    pages = extract_pages(manual(), CONFIG)
    nodes, gaps = build_nodes(*planned(pages, CONFIG, plan_page_with_notes))
    assert not [n for n in nodes if n.kind == "footnote"]
    table_node = next(n for n in nodes if "Local Facilities (1)" in text_of(n.chars))
    assert table_node.kind == "table" and table_node.table_label == "9.1A"
    cleaned, _ = repair_text(table_node.chars, CONFIG["repairs"])
    table = table_json(cleaned, table_node.table)
    assert table["caption"] == "Table 9.1A"
    [note] = table["footnotes"]
    assert note["mark"] == "(1)" and note["text"] == "(1) Applies to new construction only."
    assert note["rows"] == [0]   # only the row with "(1)"
    assert text_of(cleaned).endswith("\n(1) Applies to new construction only.")
    # The note is cut out of the concept it sat in, and the caption is added to the table's context.
    assert not any("Applies to new construction" in text_of(n.chars) for n in nodes if n.kind == "concept")
    assert table_node.header_context[0] == "Table 9.1A" and table_node.header_context[1:] == ["Index", "Subject"]
    assert not gaps or all(g.kind != "lines_between_concepts" or "Applies" not in g.detail for g in gaps)


def test_without_notes_the_nodes_are_what_they_were_before():
    pages = extract_pages(manual(), CONFIG)
    plain = build_nodes(*planned(pages, CONFIG))
    # The model may fill the new fields in; with both switched off nothing changes.
    entries, plans, tables, _ = planned(pages, CONFIG, plan_page_with_notes)
    off = build_nodes(entries, plans, tables, {})
    view = lambda built: [(n.kind, n.section_number, text_of(n.chars), n.header_context, n.footnote_ordinals)
                          for n in built[0]]
    assert view(off) == view(plain)


def test_rows_in_columns_without_ruling_lines_are_reported_not_lost():
    from uepp.services.segmentation_service import possible_text_tables

    writer = Writer()
    writer.text("1.1 Speeds", gap=20)
    writer.text("Ordinary text about speeds.", gap=20)
    for row in (("Class", "Speed", "Width"), ("A", "30", "12"), ("B", "40", "11"), ("C", "50", "10")):
        writer.text(row[0], x=72, gap=16)
        writer.text(row[1], x=200, gap=0)
        writer.text(row[2], x=330, gap=0)
    pages = extract_pages(writer.bytes(), CONFIG)
    gaps = possible_text_tables(pages, CONFIG["planner"]["text_tables"])
    assert [g.kind for g in gaps] == ["table_without_ruling"] and "4 rows" in gaps[0].detail
    # The text itself is still in the concept.
    nodes, _ = build_nodes(*planned(pages, CONFIG))
    assert "Class" in " ".join(text_of(n.chars) for n in nodes)


def test_ordinary_text_and_ruled_tables_are_not_reported_as_text_tables():
    from uepp.services.segmentation_service import possible_text_tables

    pages = extract_pages(manual(), CONFIG)
    assert possible_text_tables(pages, CONFIG["planner"]["text_tables"]) == []


def headed_pdf():
    writer = Writer()
    for text in ("CHAPTER 10 - DIVISION", "Topic 11 - Organization", "11.1 Purpose", "It sets the rules.",
                 "11.2 Scope", "It covers all work."):
        writer.text(text, gap=20)
    return writer.bytes()


def headed_plan(payload):
    concepts = [(0, 0, "10", 1), (1, 1, "11", 2), (2, 3, "11.1", 3), (4, 5, "11.2", 3)]
    return {"page_id": payload["page_id"], "tables": [], "concepts": [
        {"start": a, "end": b, "section": s, "level": lv, "heading_lines": 1} for a, b, s, lv in concepts]}


def test_a_concept_that_is_only_a_heading_joins_the_concept_under_it():
    pages = extract_pages(headed_pdf(), CONFIG)
    nodes, _ = build_nodes(*planned(pages, CONFIG, headed_plan))
    texts = [" ".join(text_of(n.chars).split()) for n in nodes]
    assert texts == ["CHAPTER 10 - DIVISION Topic 11 - Organization 11.1 Purpose It sets the rules.",
                     "11.2 Scope It covers all work."]
    first = nodes[0]
    assert first.section_number == "11.1" and [s["number"] for s in first.section_path] == ["10", "11", "11.1"]
    # All three headings are the node's heading, so no rule is looked for in them.
    assert " ".join(text_of(first.chars[: first.heading_chars]).split()) == \
        "CHAPTER 10 - DIVISION Topic 11 - Organization 11.1 Purpose"


def test_heading_only_concepts_stay_apart_when_joining_is_switched_off():
    pages = extract_pages(headed_pdf(), CONFIG)
    nodes, _ = build_nodes(*planned(pages, CONFIG, headed_plan), merge_headings=False)
    assert len(nodes) == 4


def test_a_section_without_its_own_node_is_found_through_the_node_under_it():
    from uepp.services.relationship_service import _targets

    node = {"node_id": "n1", "document_id": "d", "kind": "concept", "table_label": None, "section_number": "11.1",
            "clean_text": "CHAPTER 10 – DIVISION Topic 11 – Organization 11.1 Purpose It sets the rules.",
            "heading_end": 57, "section_path": [{"number": "10"}, {"number": "11"}, {"number": "11.1"}]}
    targets = _targets([node])
    assert {("d", "section", "11"), ("d", "section", "10"), ("d", "section", "11.1"),
            ("d", "chapter", "10"), ("d", "topic", "11")} <= set(targets)


def test_a_number_in_a_concepts_own_heading_is_not_a_reference():
    from uepp.services.relationship_service import resolve_references
    from uepp.services.text_service import explicit_references

    text = "Topic 11 – Organization Index 11.1 – Purpose The plans follow Index 11.2 for details."
    heading_end = text.index("The plans")
    nodes = [{"node_id": "n1", "document_id": "d", "kind": "concept", "table_label": None, "section_number": "11.1",
              "section_path": [{"number": "11"}, {"number": "11.1"}], "clean_text": text, "heading_end": heading_end,
              "explicit_references": explicit_references(text)},
             {"node_id": "n2", "document_id": "d", "kind": "concept", "table_label": None, "section_number": "11.2",
              "section_path": [{"number": "11"}, {"number": "11.2"}], "clean_text": "Index 11.2 – Scope Text.",
              "heading_end": 18, "explicit_references": []}]
    links, unresolved = resolve_references(nodes, [{"document_id": "d", "title": "M", "short_name": None}], "d")
    assert [(l["from"], l["to"], l["label"]) for l in links] == [("n1", "n2", "11.2")] and unresolved == []


def test_a_figure_caption_inside_a_concept_and_a_numbered_item_are_found():
    from uepp.services.relationship_service import resolve_references
    from uepp.services.text_service import explicit_references

    holder = {"node_id": "n1", "document_id": "d", "kind": "concept", "table_label": None, "section_number": "613.3",
              "section_path": [{"number": "613.3"}], "heading_end": 0,
              "raw_text": "613.3 Rates\n(5) Rate items.\nFigure 812.1 Automated Watershed\nText.",
              "clean_text": "613.3 Rates (5) Rate items. Figure 812.1 Automated Watershed Text.", "explicit_references": []}
    text = "See Figure 812.1 and Index 613.3(5) for rates."
    citing = {"node_id": "n2", "document_id": "d", "kind": "concept", "table_label": None, "section_number": "700",
              "section_path": [{"number": "700"}], "heading_end": 0, "raw_text": text, "clean_text": text,
              "explicit_references": explicit_references(text)}
    links, unresolved = resolve_references([holder, citing], [{"document_id": "d", "title": "M", "short_name": None}], "d")
    assert sorted(l["label"] for l in links if l["to"] == "n1") == ["613.3(5)", "812.1"] and unresolved == []


def test_a_pointer_to_a_figure_inside_the_same_concept_is_not_a_gap():
    from uepp.services.relationship_service import resolve_references
    from uepp.services.text_service import explicit_references

    text = "Clearances are shown (see Figure 1003.1B).\nFigure 1003.1B\nClearance diagram."
    node = {"node_id": "n1", "document_id": "d", "kind": "concept", "table_label": None, "section_number": "1003.1",
            "section_path": [{"number": "1003.1"}], "heading_end": 0, "raw_text": text,
            "clean_text": text.replace("\n", " "), "explicit_references": explicit_references(text.replace("\n", " "))}
    assert resolve_references([node], [{"document_id": "d", "title": "M", "short_name": None}], "d") == ([], [])
