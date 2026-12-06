from uepp.ingestion.chains.base import AIStep, require
from uepp.llm.prompts.classify_node_role import SYSTEM
from uepp.schemas.llm.classify_node_role import NodeRoleOutput


def validate(payload: dict, out: NodeRoleOutput) -> None:
    require(out.node_id == payload["node_id"], "node_id mismatch")


STEP = AIStep("classify_node_role", NodeRoleOutput, SYSTEM, validate)
