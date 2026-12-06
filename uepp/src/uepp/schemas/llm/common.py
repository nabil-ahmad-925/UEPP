from typing import Literal

from pydantic import BaseModel

YesNoUnclear = Literal["yes", "no", "unclear"]


class SourceQuote(BaseModel):
    node_id: str
    quote: str
