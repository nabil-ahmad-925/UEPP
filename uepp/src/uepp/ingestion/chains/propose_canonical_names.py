from uepp.ingestion.chains.base import AIStep, batch_of, require
from uepp.llm.prompts.propose_canonical_names import SYSTEM
from uepp.schemas.llm.propose_canonical_names import CanonicalNameOutput, CanonicalNamesOutput
from uepp.services.quotes import quote_in


def validate(payload: dict, out: CanonicalNameOutput) -> None:
    require(out.group_id == payload["group_id"], "group_id mismatch")
    texts = {s["node_id"]: s["text"] for s in payload["sources"]}
    require(out.quotes, "no source quote")
    for q in out.quotes:
        require(quote_in(q.quote, texts.get(q.node_id, "")), f"quote not in node: {q.quote!r}")
    name = out.canonical_name.strip().lower()
    require(name and any(name in q.quote.lower() for q in out.quotes), "canonical name is not quoted from the source")
    terms = {t.lower() for t in payload["terms"]}
    require(all(a.lower() in terms for a in out.aliases), "alias outside the group")


STEP = AIStep("propose_canonical_names", CanonicalNameOutput, SYSTEM, validate)
BATCH_STEP = batch_of(STEP, "propose_canonical_names_batch", CanonicalNamesOutput)   # many items per call
