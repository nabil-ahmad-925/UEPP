from pydantic import BaseModel


class RuleWordingOutput(BaseModel):
    item_id: str
    is_rule: bool
    reason: str
