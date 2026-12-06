from typing import Literal

from pydantic import BaseModel

NodeRole = Literal["requirement", "guidance", "definition", "table", "note", "exception", "procedure", "reference"]


class NodeRoleOutput(BaseModel):
    node_id: str
    role: NodeRole


class NodeRolesOutput(BaseModel):
    """One role per node of a batch."""

    roles: list[NodeRoleOutput]
