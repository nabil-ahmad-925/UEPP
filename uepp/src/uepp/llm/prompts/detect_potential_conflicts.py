from uepp.llm.prompts.common import GROUND_RULES

SYSTEM = GROUND_RULES + """\
Decide whether the two passages could give incompatible direction for the same situation. Different scope or conditions is not a conflict. If conflict is true, quote the conflicting words from each passage and copy each date given in the input. Never decide which source prevails.
"""
