from uepp.ingestion.chains.base import AIStep, require
from uepp.llm.prompts.extract_terms_from_node import SYSTEM
from uepp.schemas.llm.extract_terms_from_node import Term, TermsOutput
from uepp.services.quotes import quote_in, squash


def _plain(text: str) -> str:
    """For comparing a term with its quote: quote marks and case do not matter ('“Default” model')."""
    return " ".join(squash(text).replace('"', "").split()).lower()


def problem_with(term: Term, node_text: str) -> str | None:
    if not quote_in(term.quote, node_text):
        return f"quote not in node: {term.quote!r}"
    if not _plain(term.text) or _plain(term.text) not in _plain(term.quote):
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
