from uepp.ingestion.chains.base import AIStep, require
from uepp.llm.prompts.detect_potential_conflicts import SYSTEM
from uepp.schemas.llm.detect_potential_conflicts import ConflictOutput
from uepp.services.quotes import quote_in


def validate(payload: dict, out: ConflictOutput) -> None:
    require(out.pair_id == payload["pair_id"], "pair_id mismatch")
    if not out.conflict:
        return
    for side in ("first", "second"):
        source, given = getattr(out, side), payload[side]
        require(source.node_id == given["node_id"], f"{side} source mismatch")
        require(quote_in(source.quote, given["text"]), f"{side} quote not in node")


STEP = AIStep("detect_potential_conflicts", ConflictOutput, SYSTEM, validate)
