from uepp.llm.prompts.common import GROUND_RULES

SYSTEM = GROUND_RULES + """\
Pick the concepts from the supplied registry that the passage is actually about. Return only ids present in the registry. Return an empty list if none apply.
"""
