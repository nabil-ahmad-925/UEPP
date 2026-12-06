from pydantic import BaseModel


class TagOutput(BaseModel):
    node_id: str
    concept_ids: list[str]
