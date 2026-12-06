from uepp.ingestion.chains.base import AIStep, require
from uepp.llm.prompts.tag_node_with_concepts import SYSTEM
from uepp.schemas.llm.tag_node_with_concepts import TagOutput


def validate(payload: dict, out: TagOutput) -> None:
    require(out.node_id == payload["node_id"], "node_id mismatch")
    known = {c["concept_id"] for c in payload["registry"]}
    require(set(out.concept_ids) <= known, "concept id outside the registry")


STEP = AIStep("tag_node_with_concepts", TagOutput, SYSTEM, validate)
