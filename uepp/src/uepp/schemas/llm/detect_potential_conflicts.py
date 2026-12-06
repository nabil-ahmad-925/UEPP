from pydantic import BaseModel


class ConflictSource(BaseModel):
    node_id: str
    quote: str
    date: str


class ConflictOutput(BaseModel):
    pair_id: str
    conflict: bool
    first: ConflictSource
    second: ConflictSource
    reason: str
