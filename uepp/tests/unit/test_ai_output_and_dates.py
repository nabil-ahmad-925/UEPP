"""Item 9, 11 and 15 of the gap list: loose AI quotes, spelled-out numbers, retries, pages with no date."""
import json
from types import SimpleNamespace

from langchain_core.messages import SystemMessage
from langchain_core.runnables import RunnableLambda

from uepp.ingestion.chains import extract_terms_from_node as terms
from uepp.ingestion.chains.base import AIStep, InvalidOutput, ask_model
from uepp.schemas.ingestion import Page
from uepp.schemas.llm.extract_terms_from_node import Term, TermsOutput
from uepp.services.conditions import numbers_are_quoted
from uepp.services.date_service import inherit_missing_dates


def term(text, quote):
    return Term(text=text, kind="quantity", quote=quote)


def split(node_text, *found):
    return terms.split_terms(node_text, TermsOutput(node_id="n", terms=list(found)))


# --- 9: terms ---

def test_a_term_with_a_wrong_quote_is_tied_to_the_text():
    text = "Cover the pipe. The public entity may not deny the benefits of the program."
    good, dropped = split(text, term("public entity", "an entity of the public"))
    assert dropped == [] and good[0].text == "public entity"
    assert good[0].quote == "The public entity may not deny the benefits of the program."


def test_a_hyphen_a_plural_and_case_do_not_drop_a_term():
    text = "A rainfall runoff model is used for flexible culverts."
    good, dropped = split(text, term("Rainfall-runoff Model", "x"), term("flexible culvert", "x"))
    assert dropped == [] and [t.text for t in good] == ["rainfall runoff model", "flexible culverts"]


def test_words_that_are_not_next_to_each_other_are_still_dropped():
    good, dropped = split("A flexible pavement layer is placed.", term("flexible layer", "flexible pavement layer"))
    assert good == [] and dropped == ["term not in quote: 'flexible layer'"]


def test_a_cell_divider_or_row_of_dots_does_not_join_words():
    for text in ("intercity bus | terminals", "daily maximum ........ ocean level"):
        first, last = text.split()[0], text.split()[-1]
        assert split(text, term(f"{first} {last}", "x"))[0] == []


# --- 15: numbers and retries ---

def test_a_number_written_in_words_counts_as_quoted():
    assert numbers_are_quoted("3", "exceeds three in 1,600 feet")
    assert numbers_are_quoted("1", "at least one foot of material")
    assert numbers_are_quoted("25", "twenty-five percent")
    assert not numbers_are_quoted("4", "exceeds three in 1,600 feet")


def test_the_retry_tells_the_model_why_the_first_answer_was_rejected():
    seen = []

    def answer(messages):
        seen.append(messages)
        return {"parsed": SimpleNamespace(ok=len(seen) > 1), "parsing_error": None}

    def validate(payload, out):
        if not out.ok:
            raise InvalidOutput("quote not in node: 'abc'")

    step = AIStep("s", None, "Be exact.", validate)
    result = ask_model(step, RunnableLambda(answer), {"node_id": "n"})
    assert result.output.ok and len(seen) == 2
    assert seen[0][0].content == "Be exact."
    retry_system = seen[1][0]
    assert isinstance(retry_system, SystemMessage) and "quote not in node: 'abc'" in retry_system.content
    assert json.loads(seen[1][-1].content) == {"node_id": "n"}          # the question itself is unchanged


# --- 11: dates ---

def page(number, date=None, text="text"):
    return Page(pdf_page=number, width=0, height=0, lines=[], revision_date=date, raw_text=text)


def test_a_page_takes_the_date_its_neighbours_agree_on():
    pages = [page(1, "May 1, 2020"), page(2), page(3, "May 1, 2020")]
    assert inherit_missing_dates(pages, {}, 5) == [(2, "May 1, 2020", 1, 3)]
    assert pages[1].revision_date == "May 1, 2020"


def test_neighbours_that_disagree_or_are_too_far_leave_the_page_undated():
    for pages in ([page(1, "A"), page(2), page(3, "B")],                  # disagree
                  [page(1, "A"), page(2), page(9, "A")],                  # after is out of the window
                  [page(1), page(2), page(3, "A")]):                      # nothing before
        assert inherit_missing_dates(pages, {}, 5) == [] and pages[1].revision_date is None


def test_skipped_and_empty_pages_are_left_alone():
    pages = [page(1, "A"), page(2), page(3, text=" "), page(4, "A")]
    assert inherit_missing_dates(pages, {2: "contents"}, 5) == []
