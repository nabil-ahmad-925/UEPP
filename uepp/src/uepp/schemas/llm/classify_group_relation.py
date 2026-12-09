from typing import Literal

from pydantic import BaseModel

from uepp.schemas.llm.common import SourceQuote


class GroupRelationOutput(BaseModel):
    group_id: str
    relation: Literal["ALIAS", "DISTINCT_FROM", "HAS_SUBTYPE", "NONE"]
    parent: Literal["first", "second", "not_applicable"]
    reason: str
    quotes: list[SourceQuote]


class GroupRelationsOutput(BaseModel):
    """The answers for a batch."""

    results: list[GroupRelationOutput]
