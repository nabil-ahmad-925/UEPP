from typing import Literal

from pydantic import BaseModel

from uepp.schemas.llm.common import YesNoUnclear


class VerificationOutput(BaseModel):
    relationship_id: str
    type_ok: YesNoUnclear
    direction_ok: YesNoUnclear
    scope_ok: YesNoUnclear
    conditions_ok: YesNoUnclear
    evidence_sufficiency: Literal["sufficient", "conflicting", "unresolved"]
    conflicting_node_id: str | None  # the other passage that points the other way
    reason: str


class VerificationsOutput(BaseModel):
    """The answers for a batch."""

    results: list[VerificationOutput]
