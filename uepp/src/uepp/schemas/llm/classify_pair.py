from typing import Literal

from pydantic import BaseModel

RelationshipType = Literal[
    "EXPLICIT_REFERENCE", "DEFINES", "DEPENDS_ON", "APPLIES_TO", "CONDITION_FOR", "EXCEPTION_TO",
    "MODIFIES_OR_LIMITS", "QUALIFIED_BY", "PROVIDES_METHOD", "CLASSIFIED_AS", "GOVERNED_BY",
    "HAS_SUBTYPE", "DISTINCT_FROM", "POTENTIAL_CONFLICT", "RELATED_TOPIC",
]


class PairOutput(BaseModel):
    pair_id: str
    type: RelationshipType
    direction: Literal["first_to_second", "second_to_first"]
    evidence_node_id: str
    evidence_quote: str
    justification: str  # why the link matters for applying a requirement
    conditions: list[str]
    uncertainty: str
    confidence: float
