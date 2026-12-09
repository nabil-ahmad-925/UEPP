from pydantic import BaseModel

from uepp.schemas.llm.common import SourceQuote


class CanonicalNameOutput(BaseModel):
    group_id: str
    canonical_name: str
    description: str
    properties: list[str]
    aliases: list[str]
    quotes: list[SourceQuote]


class CanonicalNamesOutput(BaseModel):
    """The answers for a batch."""

    results: list[CanonicalNameOutput]
