"""The tree is returned flat (parent_id links) because structured output schemas cannot recurse.

There is deliberately no field for whether a condition holds: only meaning is stored (V5 F02).
An empty string means "not set": the API limits how many nullable fields a schema may have.
"""
from typing import Literal

from pydantic import BaseModel


class Effect(BaseModel):
    description: str  # what applies, in the source's terms
    value: str
    unit: str
    applies_to: str
    source_node: str
    quote: str


class ConditionItem(BaseModel):
    item_id: str
    parent_id: str  # empty on the root
    role: Literal["item", "condition", "effect_when"]  # condition and effect_when sit under UNLESS
    op: Literal["ALL", "ANY", "UNLESS", "FACT"]        # FACT for a single condition, otherwise a group
    branch: str
    fact: str
    compare: str
    value: str
    unit: str
    source_node: str
    quote: str
    judgment_required: bool
    effect: Effect | None  # only on UNLESS


class ConditionsOutput(BaseModel):
    node_id: str
    kind: Literal["requirement", "exception"]
    logic_clear: bool       # false when the source does not settle whether conditions combine by AND or OR
    logic_note: str
    limit: Effect | None    # the value the requirement or exception itself sets
    items: list[ConditionItem]
