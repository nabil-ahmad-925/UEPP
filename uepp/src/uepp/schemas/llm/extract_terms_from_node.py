from pydantic import BaseModel


class Term(BaseModel):
    text: str
    kind: str
    quote: str


class TermsOutput(BaseModel):
    node_id: str
    terms: list[Term]
