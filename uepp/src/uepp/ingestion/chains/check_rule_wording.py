from uepp.ingestion.chains.base import AIStep, batch_of, require
from uepp.llm.prompts.check_rule_wording import SYSTEM
from uepp.schemas.llm.check_rule_wording import RuleWordingOutput, RuleWordingsOutput


def validate(payload: dict, out: RuleWordingOutput) -> None:
    require(out.item_id == payload["item_id"], "item_id mismatch")


STEP = AIStep("check_rule_wording", RuleWordingOutput, SYSTEM, validate)
BATCH_STEP = batch_of(STEP, "check_rule_wordings", RuleWordingsOutput)   # many sentences per call
