from uepp.ingestion.chains.base import AIStep, require
from uepp.llm.prompts.check_rule_wording import SYSTEM
from uepp.schemas.llm.check_rule_wording import RuleWordingOutput


def validate(payload: dict, out: RuleWordingOutput) -> None:
    require(out.item_id == payload["item_id"], "item_id mismatch")


STEP = AIStep("check_rule_wording", RuleWordingOutput, SYSTEM, validate)
