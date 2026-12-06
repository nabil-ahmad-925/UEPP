from uepp.ingestion.chains.base import AIStep, require
from uepp.llm.prompts.classify_pair import SYSTEM
from uepp.schemas.llm.classify_pair import PairOutput


def validate(payload: dict, out: PairOutput) -> None:
    # The evidence quote is checked afterwards: an unproven quote is downgraded, not retried.
    require(out.pair_id == payload["pair_id"], "pair_id mismatch")
    require(0.0 <= out.confidence <= 1.0, "confidence outside 0..1")


STEP = AIStep("classify_pair", PairOutput, SYSTEM, validate)
