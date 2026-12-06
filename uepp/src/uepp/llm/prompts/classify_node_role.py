from uepp.llm.prompts.common import GROUND_RULES

SYSTEM = GROUND_RULES + """\
Classify the role of the passage as exactly one of: requirement, guidance, definition, table, note, exception, procedure, reference.
"""

BATCH_SYSTEM = GROUND_RULES + """\
The input has a list of passages under "nodes". Classify each passage on its own, as exactly one of: \
requirement, guidance, definition, table, note, exception, procedure, reference.
Return one entry per passage, with its node_id copied unchanged. Do not skip, repeat or add passages.
"""
