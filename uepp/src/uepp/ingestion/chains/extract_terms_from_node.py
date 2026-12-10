import re

from uepp.ingestion.chains.base import AIStep, require
from uepp.llm.prompts.extract_terms_from_node import SYSTEM
from uepp.schemas.llm.extract_terms_from_node import Term, TermsOutput
from uepp.services.quotes import quote_in, squash


def _plain(text: str) -> str:
    """For comparing a term with its quote: quote marks and case do not matter ('“Default” model')."""
    return " ".join(squash(text).replace('"', "").split()).lower()


_CODE = r"[a-z]{0,4}\d(?:[a-z0-9]|[.\-](?=\d))*"


def _shortened_in(term: str, quote: str) -> bool:
    """"Standard Plan A10D" is written as "Standard Plan A10C and A10D": the name is shared by the list."""
    name, _, code = term.rpartition(" ")
    if not name or not re.fullmatch(_CODE, code):
        return False
    others = rf"(?:{_CODE}(?:, ?(?:and |or )?| (?:and|or|&) ))+"
    return bool(re.search(rf"\b{re.escape(name)}s? {others}{re.escape(code)}(?![a-z0-9]|[.\-]\d)", quote))


def problem_with(term: Term, node_text: str) -> str | None:
    if not quote_in(term.quote, node_text):
        return f"quote not in node: {term.quote!r}"
    name, quote = _plain(term.text), _plain(term.quote)
    if not name or not (name in quote or _shortened_in(name, quote)):
        return f"term not in quote: {term.text!r}"
    return None


def split_terms(node_text: str, out: TermsOutput) -> tuple[list[Term], list[str]]:
    """The terms that are really in the text, and why each of the others was dropped."""
    good, problems = [], []
    for term in out.terms:
        if problem := problem_with(term, node_text):
            problems.append(problem)
        else:
            good.append(term)
    return good, problems


def validate(payload: dict, out: TermsOutput) -> None:
    require(out.node_id == payload["node_id"], "node_id mismatch")
    good, problems = split_terms(payload["text"], out)
    # One bad term must not lose the good ones. Ask again only when nothing is usable.
    require(good or not problems, "; ".join(problems))


STEP = AIStep("extract_terms_from_node", TermsOutput, SYSTEM, validate)
