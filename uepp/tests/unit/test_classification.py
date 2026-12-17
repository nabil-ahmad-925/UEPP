"""Cases shaped like T19, on constructed data. The real T19 needs UEPP's manuals."""
from uepp.config.settings import AppConfig
from uepp.services.classification_service import (
    check_authority_model, classify_requirement, drop_non_rules, rule_wording_payloads,
)

CONFIG = AppConfig().ingestion


def node(node_id, text, section, *, kind="paragraph", bold=False, underline=False, table=None, heading=""):
    spans = [{"start": 0, "end": len(text), "bold": bold, "underline": underline}] if bold or underline else []
    cells = []
    if kind == "table_row":
        split = text.index(" | ")
        cells = [{"start": 0, "end": split}, {"start": split + 3, "end": len(text)}]
    return {"node_id": node_id, "clean_text": text, "section_number": section, "kind": kind, "table_label": table,
            "formatting": spans, "cells": cells, "section_path": [{"number": section, "title": heading}]}


def method(kind, name, table=None, formatting="none", words=()):
    return {"type": kind, "requirement_class": name, "table_label": table, "formatting": formatting,
            "words": list(words), "source_location": "rules", "source_quote": "-"}


MODEL = {"status": "RESOLVED", "unresolved_reason": None, "methods": [
    method("table", "boldface", "A", "bold"), method("table", "underlined", "B", "underline"),
    method("words", "underlined", words=["should"]), method("words", "boldface", words=["shall"])]}
ROWS = [
    node("a1", "203.1 | Local Facilities", None, kind="table_row", table="A"),
    node("b1", "203.1 | Local Facilities", None, kind="table_row", table="B"),
]


def classify(clause_node, rows=ROWS, model=MODEL):
    found = classify_requirement([*rows, clause_node], model, CONFIG["classification"], CONFIG["modal_words"])
    return check_authority_model(found, model)


def test_same_subject_rows_are_told_apart_by_formatting():
    for flag, expected, row in (("bold", "boldface", "a1"), ("underline", "underlined", "b1")):
        result = classify(node("n", "Local facilities shall use it.", "203.1", **{flag: True}))[0]
        assert (result["requirement_class"], result["matched_row_node_id"]) == (expected, row)


def test_modal_word_alone_never_assigns_a_formatted_class():
    for sentence in ("Local facilities should use it.", "Local facilities shall use it."):
        result = classify(node("n", sentence, "203.1"))[0]
        assert result["class_status"] == "UNRESOLVED" and result["requirement_class"] is None


def test_conflicting_rows_are_unresolved():
    model = {**MODEL, "methods": [method("table", "one", "A"), method("table", "two", "B")]}
    result = classify(node("n", "Local facilities shall use it.", "203.1"), model=model)[0]
    assert result["class_status"] == "UNRESOLVED" and "conflicting" in result["unresolved_reason"]


def test_formatting_mismatch_is_unresolved():
    result = classify(node("n", "Local facilities shall use it.", "203.1", underline=True), rows=ROWS[:1])[0]
    assert result["class_status"] == "UNRESOLVED" and "mismatch" in result["unresolved_reason"]


def test_subject_selects_between_rows_of_one_index():
    rows = [node("a", "504.3 | Ramp lane width", None, kind="table_row", table="A"),
            node("b", "504.3 | Ramp metering storage", None, kind="table_row", table="B")]
    result = classify(node("n", "Ramp metering storage should be provided.", "504.3", underline=True), rows)[0]
    assert result["matched_row_node_id"] == "b"


def test_word_list_manual():
    model = {"status": "RESOLVED", "methods": [method("words", "required", words=["shall"]),
                                              method("words", "optional", words=["may"])]}
    assert classify(node("n", "Staff shall file it.", "2-1"), [], model)[0]["requirement_class"] == "required"
    mixed = classify(node("n", "Staff shall file it and may copy it.", "2-1"), [], model)[0]
    assert mixed["class_status"] == "UNRESOLVED"


def test_unresolved_model_never_guesses():
    model = {"status": "UNRESOLVED", "unresolved_reason": "no rules stated", "methods": []}
    result = classify(node("n", "Layers shall be named.", "1.1"), [], model)[0]
    assert result["class_status"] == "UNRESOLVED" and "no rules stated" in result["unresolved_reason"]


WORD_MODEL = {"status": "RESOLVED", "unresolved_reason": None, "methods": [
    method("words", "boldface", formatting="bold", words=["shall", "must"]),
    method("words", "underlined", formatting="underline", words=["should"]),
    method("formatting", "underlined", formatting="underline")]}


def test_formatting_alone_assigns_the_class_in_a_manual_without_tables():
    result = classify(node("n", "Do not perpetuate mistakes.", "1", underline=True), rows=[], model=WORD_MODEL)[0]
    assert (result["requirement_class"], result["class_basis"]) == ("underlined", "formatting")
    assert result["matched_method"]["type"] == "formatting"


def test_formatting_does_not_decide_headings_mixed_marks_or_contradicting_words():
    for text, marks in (("Master Topographic File", {"bold": True}),
                        ("Both marks are on this sentence.", {"bold": True, "underline": True}),
                        ("The plans must show it.", {"underline": True})):
        result = classify(node("n", text, "1", **marks), rows=[], model=WORD_MODEL)[0]
        assert result["class_status"] == "UNRESOLVED", text


def test_word_match_keeps_its_basis():
    result = classify(node("n", "The designer should confer.", "1", underline=True), rows=[], model=WORD_MODEL)[0]
    assert (result["requirement_class"], result["class_basis"]) == ("underlined", "defining_word")


def test_each_bullet_is_judged_on_its_own():
    text = "● Use one model per file ● The foot unit must be defined ● Use the supplied library"
    results = classify(node("list", text, "2-1.1", kind="list_item"), rows=[], model=WORD_MODEL)
    assert [r["clause_text"] for r in results] == ["● The foot unit must be defined"]


def test_a_rejected_key_word_match_loses_its_class_and_nothing_else_changes():
    intro = node("intro", "Topics covered:", "2-1.1")
    topic = node("topic", "How staging must be shown. Plans must follow this manual.", "2-1.1")
    clauses = classify_requirement([intro, topic], WORD_MODEL, CONFIG["classification"], CONFIG["modal_words"])
    payloads = rule_wording_payloads(clauses, [intro, topic])
    assert [p["item_id"] for p in payloads] == ["topic#0", "topic#1"]
    assert payloads[0]["list_introduction"] == "Topics covered:"
    first, second = drop_non_rules(clauses, {"topic#0": "a topic"})
    assert first["class_status"] == "UNRESOLVED" and first["requirement_class"] is None
    assert first["unresolved_reason"] == "not a rule: a topic"
    assert second == clauses[1]


def test_a_descriptive_will_clause_is_not_a_rule_and_makes_no_gap():
    found = classify(node("p1", "Such flows will typically transition directly to channel flow.", "203.2"))
    assert found[0]["unresolved_reason"].startswith("not a rule")


def test_a_must_clause_with_no_rule_stays_unresolved():
    found = classify(node("p2", "Recycling of existing pavement must be considered in all cases.", "203.2"))
    assert found[0]["class_status"] == "UNRESOLVED" and not found[0]["unresolved_reason"].startswith("not a rule")


def test_numbers_and_capitalised_word_lists_are_not_clauses():
    for text in ("160 180 200 220 240 260", "SEVERANCE DAMAGES SHADE REQUIREMENTS SHALL SHEET FLOW"):
        assert classify(node("j", text, "203.2", bold=True)) == []
