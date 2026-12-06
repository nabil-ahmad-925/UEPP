from typing import Literal

from pydantic import BaseModel


class AuthorityMethod(BaseModel):
    type: Literal["table", "words", "formatting"]
    requirement_class: str
    table_label: str | None
    words: list[str]
    formatting: Literal["bold", "underline", "none"]
    source_quote: str
    source_location: str  # node_id of the quoted node


class AuthorityModelOutput(BaseModel):
    document_id: str
    edition: str
    methods: list[AuthorityMethod]
    order_of_use: list[str]
    status: Literal["RESOLVED", "UNRESOLVED"]
    unresolved_reason: str | None
