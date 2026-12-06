from uepp.ingestion.chains.base import AIStep, require
from uepp.llm.prompts.discover_authority_model import SYSTEM
from uepp.schemas.llm.discover_authority_model import AuthorityModelOutput
from uepp.services.quotes import normalize_label, quote_in


def validate(payload: dict, out: AuthorityModelOutput) -> None:
    require(out.document_id == payload["document_id"], "document_id mismatch")
    texts = {n["node_id"]: n["text"] for n in payload["passages"]}
    labels = {normalize_label(t) for t in payload["table_labels"]}
    for m in out.methods:
        require(quote_in(m.source_quote, texts.get(m.source_location, "")), f"quote not in node: {m.source_quote!r}")
        if m.type == "table":
            require(m.table_label and normalize_label(m.table_label) in labels, f"unknown table {m.table_label!r}")
        if m.type == "words":
            require(m.words, "words method without words")
            require(all(w.lower() in m.source_quote.lower() or w.lower() in texts[m.source_location].lower()
                        for w in m.words), "word not found in the cited node")
        if m.type == "formatting":
            require(m.formatting != "none", "formatting method without formatting")
    if out.status == "RESOLVED":
        require(out.methods, "resolved model without methods")
    else:
        require(out.unresolved_reason, "unresolved without a reason")


STEP = AIStep("discover_authority_model", AuthorityModelOutput, SYSTEM, validate)
