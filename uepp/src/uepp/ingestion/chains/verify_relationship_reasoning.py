from uepp.ingestion.chains.base import AIStep, batch_of, require
from uepp.llm.prompts.verify_relationship_reasoning import SYSTEM
from uepp.schemas.llm.verify_relationship_reasoning import VerificationOutput, VerificationsOutput


def validate(payload: dict, out: VerificationOutput) -> None:
    require(out.relationship_id == payload["relationship_id"], "relationship_id mismatch")
    if out.evidence_sufficiency == "conflicting":
        others = {p["node_id"] for p in payload["other_passages"]}
        require(out.conflicting_node_id in others, "conflicting evidence must name one of the other passages")
    else:
        require(out.conflicting_node_id is None, "conflicting_node_id given without conflicting evidence")


STEP = AIStep("verify_relationship_reasoning", VerificationOutput, SYSTEM, validate)
BATCH_STEP = batch_of(STEP, "verify_relationships_reasoning", VerificationsOutput)   # many items per call
