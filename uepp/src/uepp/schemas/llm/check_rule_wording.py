from pydantic import BaseModel


class RuleWordingOutput(BaseModel):
    item_id: str
    is_rule: bool
    reason: str


class RuleWordingsOutput(BaseModel):
    results: list[RuleWordingOutput]
