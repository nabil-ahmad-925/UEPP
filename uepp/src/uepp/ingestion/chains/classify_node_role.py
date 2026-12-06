from uepp.ingestion.chains.base import AIStep, require
from uepp.llm.prompts.classify_node_role import BATCH_SYSTEM, SYSTEM
from uepp.schemas.llm.classify_node_role import NodeRoleOutput, NodeRolesOutput


def validate(payload: dict, out: NodeRoleOutput) -> None:
    require(out.node_id == payload["node_id"], "node_id mismatch")


def validate_batch(payload: dict, out: NodeRolesOutput) -> None:
    asked = [n["node_id"] for n in payload["nodes"]]
    answered = [r.node_id for r in out.roles]
    require(sorted(answered) == sorted(asked), "the answer does not have exactly one role for each node asked")


STEP = AIStep("classify_node_role", NodeRoleOutput, SYSTEM, validate)           # one node per call
BATCH_STEP = AIStep("classify_node_roles", NodeRolesOutput, BATCH_SYSTEM, validate_batch)  # many nodes per call
