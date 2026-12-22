"""Classification cases from V5 (A3, Section 6 T19, Section 7).

Quoted clauses and row subjects follow V5. Surrounding sentences and headings are constructed,
so these do not replace T19 on the real manuals.
"""
import pytest

from uepp.config.settings import AppConfig
from uepp.services.classification_service import check_authority_model, classify_requirement

CONFIG = AppConfig().ingestion


def node(node_id, text, section, *, kind="paragraph", bold=(), underline=(), table=None, headings=()):
    """bold and underline list the substrings that carry that formatting."""
    spans = [{"start": text.index(s), "end": text.index(s) + len(s), "bold": flag == "bold",
              "underline": flag == "underline"}
             for flag, parts in (("bold", bold), ("underline", underline)) for s in parts]
    cells = []
    if kind == "table_row":
        split = text.index(" | ")
        cells = [{"start": 0, "end": split}, {"start": split + 3, "end": len(text)}]
    return {"node_id": node_id, "clean_text": text, "section_number": section, "kind": kind, "table_label": table,
            "formatting": spans, "cells": cells,
            "section_path": [{"number": section, "title": title} for title in headings]}


def row(node_id, table, text):
    return node(node_id, text, None, kind="table_row", table=table)


def method(kind, name, table=None, formatting="none", words=()):
    return {"type": kind, "requirement_class": name, "table_label": table, "formatting": formatting,
            "words": list(words), "source_location": "rules", "source_quote": "-"}


HDM = {"status": "RESOLVED", "unresolved_reason": None, "methods": [
    method("table", "boldface", "82.1A", "bold"),
    method("table", "underlined", "82.1B", "underline"),
    method("table", "decision_requiring_approvals", "82.1C"),
    method("words", "absolute", words=["must", "is required", "without exception", "is to be", "in no event"]),
    method("words", "permissive", words=["may"]),
    method("words", "boldface", words=["shall"]),
    method("words", "underlined", words=["should"]),
]}
ROWS = [
    row("a1", "82.1A", "203.1 | Horizontal Alignment - Local Facilities"),
    row("a2", "82.1A", "203.1 | Horizontal Alignment and Stopping Sight Distance"),
    row("b1", "82.1B", "203.1 | Horizontal Alignment - Local Facilities"),
    row("c1", "82.1C", "108.7 | Coordination With the FHWA - Approvals"),
]

STOPPING = ("Horizontal alignment shall provide at least the minimum stopping sight distance "
            "for the chosen design speed.")
UNIFORM = "Horizontal alignment should provide for safe and continuous operation at a uniform design speed."
LOCAL_LEAD = "Local facilities that cross the highway are covered here."
PREVAIL = "AASHTO standards shall prevail."
AGENCY = "Then the local agency standards should prevail."


def section_203_1():
    heading = ("Horizontal Alignment",)
    return [
        node("p1", f"{STOPPING} {UNIFORM}", "203.1", bold=[STOPPING], headings=heading),
        node("p2", LOCAL_LEAD, "203.1", headings=heading),
        node("p3", f"{PREVAIL} {AGENCY}", "203.1", bold=[PREVAIL], underline=[AGENCY], headings=heading),
    ]


def run(nodes, model, rows=()):
    found = classify_requirement([*rows, *nodes], model, CONFIG["classification"], CONFIG["modal_words"])
    return {c["clause_text"]: c for c in check_authority_model(found, model)}


@pytest.mark.parametrize("clause,expected,matched", [
    (PREVAIL, "boldface", "a1"),        # T19 (1)
    (AGENCY, "underlined", "b1"),       # T19 (2)
    (STOPPING, "boldface", "a2"),       # T19 (3)
    (UNIFORM, None, None),              # T19 (4): "should" alone
])
def test_t19_203_1(clause, expected, matched):
    result = run(section_203_1(), HDM, ROWS)[clause]
    assert (result["requirement_class"], result["matched_row_node_id"] if expected else None) == (expected, matched)
    assert result["class_status"] == ("SOURCE_DEFINED" if expected else "UNRESOLVED")


def test_t19_sentence_with_no_context_is_not_guessed():
    result = run([node("n", PREVAIL, "203.1", bold=[PREVAIL])], HDM, ROWS)[PREVAIL]
    assert result["class_status"] == "UNRESOLVED"


def test_t19_203_4_absolute_and_permissive():
    absolute = "For central angles larger than 30 minutes, a curve is required without exception."
    listed = "The curve length should be 800 feet."
    permissive = "A parabolic curve may be used."
    found = run([node("n", f"{absolute} {listed} {permissive}", "203.4")], HDM, ROWS)
    assert found[absolute]["requirement_class"] == "absolute"             # T19 (5)
    assert found[listed]["class_status"] == "UNRESOLVED"                        # T19 (6)
    assert found[permissive]["requirement_class"] == "permissive"         # T19 (6)


APPROVALS = "The District Directors are responsible for obtaining formal FHWA approval for the following items."


def test_t19_108_7_row_match_without_modal_word_or_formatting():
    other = "The offices keep their own project files."
    found = run([node("n", f"{APPROVALS} {other}", "108.7(2)", kind="list_item")], HDM, ROWS)
    result = found[APPROVALS]                                             # T19 (7)
    assert (result["requirement_class"], result["matched_row_node_id"]) == ("decision_requiring_approvals", "c1")
    assert other not in found                                             # plain statements are not recorded


def test_decision_row_matched_to_bold_clause_fails_the_cross_check():
    result = run([node("n", APPROVALS, "108.7(2)", bold=[APPROVALS])], HDM, ROWS)[APPROVALS]
    assert result["class_status"] == "UNRESOLVED" and "mismatch" in result["unresolved_reason"]


# PPM 1-1.2: the class comes from the word list.
def ppm(formatting: bool):
    mark = (lambda f: f) if formatting else (lambda f: "none")
    return {"status": "RESOLVED", "unresolved_reason": None, "methods": [
        method("words", "boldface", formatting=mark("bold"), words=["shall", "must", "do not use", "are to be", "is to be"]),
        method("words", "underlined", formatting=mark("underline"), words=["should"]),
        method("words", "permissive", words=["may", "option", "can"]),
    ]}


@pytest.mark.parametrize("declared", [True, False])
@pytest.mark.parametrize("bold", [True, False])
def test_ppm_word_list_decides(declared, bold):
    text = "The plans shall be completed on Level 62."
    result = run([node("n", text, "2-3.5", bold=[text] if bold else [])], ppm(declared))[text]
    assert result["requirement_class"] == "boldface"


@pytest.mark.parametrize("text,expected", [
    ("Do not use abbreviations in titles.", "boldface"),
    ("A symbol is an option for this sheet.", "permissive"),
    ("The list should be shown.", "underlined"),
])
def test_ppm_listed_words_make_a_clause(text, expected):
    assert run([node("n", text, "2-3.5")], ppm(True))[text]["requirement_class"] == expected


def test_ppm_unlisted_word_is_unresolved():
    text = "Districts will be responsible for all As-Built road plans."
    assert run([node("n", text, "2-3.5")], ppm(True))[text]["class_status"] == "UNRESOLVED"


def test_ppm_formatting_that_contradicts_the_word_is_unresolved():
    text = "The list should be shown."
    result = run([node("n", text, "2-3.5", bold=[text])], ppm(True))[text]
    assert result["class_status"] == "UNRESOLVED" and "mismatch" in result["unresolved_reason"]


def hdm_2020():
    """The rules as the HDM states them: "should" in underlined type, and plain "should", "may", "can"."""
    return {"status": "RESOLVED", "unresolved_reason": None, "methods": [
        method("formatting", "Boldface Standards", formatting="bold"),
        method("words", "Boldface Standards", formatting="bold", words=["shall"]),
        method("formatting", "Underlined Standards", formatting="underline"),
        method("words", "Underlined Standards", formatting="underline", words=["should"]),
        method("words", "Permissive Standards", words=["should", "may", "can"]),
        method("words", "Procedures by others", words=["will"]),
    ]}


@pytest.mark.parametrize("underlined, expected", [(True, "Underlined Standards"), (False, "Permissive Standards")])
def test_the_clause_formatting_settles_a_word_two_classes_share(underlined, expected):
    text = "Shoulders should be 8 feet wide."
    result = run([node("n", text, "302.1", underline=[text] if underlined else [])], hdm_2020())[text]
    assert result["requirement_class"] == expected and result["class_status"] == "SOURCE_DEFINED"


def test_two_plain_word_rules_still_conflict():
    text = "The district should notify the agency, which will review it."
    result = run([node("n", text, "302.1")], hdm_2020())[text]
    assert result["class_status"] == "UNRESOLVED" and "conflicting word rules" in result["unresolved_reason"]
