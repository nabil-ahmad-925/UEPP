from uepp.ingestion.chains.base import AIStep, batch_of, require
from uepp.llm.prompts.classify_group_relation import SYSTEM
from uepp.schemas.llm.classify_group_relation import GroupRelationOutput, GroupRelationsOutput
from uepp.services.quotes import quote_in


def validate(payload: dict, out: GroupRelationOutput) -> None:
    require(out.group_id == payload["group_id"], "group_id mismatch")
    if out.relation == "NONE":
        return
    texts = {s["node_id"]: s["text"] for side in ("first", "second") for s in payload[side]["sources"]}
    require(out.quotes, "no source quote")
    for q in out.quotes:
        require(quote_in(q.quote, texts.get(q.node_id, "")), f"quote not in node: {q.quote!r}")
    require((out.parent != "not_applicable") == (out.relation == "HAS_SUBTYPE"), "parent inconsistent with relation")


STEP = AIStep("classify_group_relation", GroupRelationOutput, SYSTEM, validate)
BATCH_STEP = batch_of(STEP, "classify_group_relations", GroupRelationsOutput)   # many items per call
