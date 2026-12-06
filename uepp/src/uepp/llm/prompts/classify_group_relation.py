from uepp.llm.prompts.common import GROUND_RULES

SYSTEM = GROUND_RULES + """\
Decide how the two term groups relate: ALIAS (same concept under different names), DISTINCT_FROM (similar names, different concepts), HAS_SUBTYPE (one is a kind of the other; set parent to the broader one), or NONE. Set parent to not_applicable unless HAS_SUBTYPE. Support any answer other than NONE with quotes.
"""
