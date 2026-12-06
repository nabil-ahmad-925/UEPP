from uepp.llm.prompts.common import GROUND_RULES

SYSTEM = GROUND_RULES + """\
Classify the role of the passage as exactly one of: requirement, guidance, definition, table, note, exception, procedure, reference.
"""
