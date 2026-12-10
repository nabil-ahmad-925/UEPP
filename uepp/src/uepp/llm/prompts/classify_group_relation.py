from uepp.llm.prompts.common import GROUND_RULES

SYSTEM = GROUND_RULES + """\
Decide how the two term groups relate: ALIAS (same concept under different names), DISTINCT_FROM, HAS_SUBTYPE (one is a kind of the other; set parent to the broader one), or NONE. Set parent to not_applicable unless HAS_SUBTYPE. Support any answer other than NONE with quotes.
DISTINCT_FROM is only for two concepts that a reader could easily mistake for each other, because their names or purposes are very close and the difference matters, or that a passage says are different. Most pairs of different things are NONE: being different, sharing a word or belonging to the same subject is not enough.
A passage with "introduced_by" is an item of a list, and the passage with that node_id introduces the list. When the introduction says its items are the types or categories of one group, and an item names the other group, answer HAS_SUBTYPE.
"""
