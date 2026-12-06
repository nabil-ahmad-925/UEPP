from uepp.ingestion.chains.base import AIStep, require
from uepp.llm.prompts.extract_terms_from_node import SYSTEM
from uepp.schemas.llm.extract_terms_from_node import TermsOutput
from uepp.services.quotes import quote_in


def validate(payload: dict, out: TermsOutput) -> None:
    require(out.node_id == payload["node_id"], "node_id mismatch")
    for term in out.terms:
        require(quote_in(term.quote, payload["text"]), f"quote not in node: {term.quote!r}")
        require(term.text.strip() and term.text.lower() in term.quote.lower(), f"term not in quote: {term.text!r}")


STEP = AIStep("extract_terms_from_node", TermsOutput, SYSTEM, validate)
