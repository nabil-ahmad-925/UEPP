from uepp.llm.prompts.common import GROUND_RULES

SYSTEM = GROUND_RULES + """\
Another step proposed a relationship between two passages. Check it independently against the passages. Answer yes, no or unclear for: the relationship type, its direction (source to target), its scope (it applies as widely as claimed and no wider), and its conditions (all stated conditions are captured and none invented). Also judge the evidence: sufficient, unresolved (the passages do not settle it), or conflicting (one of the other_passages points the other way; give its node_id in conflicting_node_id, otherwise null). Give a one-line reason.
"""
