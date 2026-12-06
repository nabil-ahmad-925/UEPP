from uepp.llm.prompts.common import GROUND_RULES

SYSTEM = GROUND_RULES + """\
From these passages and table samples, state how this manual marks the force of its requirements. A method is type table (a named table lists which items belong to a class; give table_label), words (listed words signal a class; give words), or formatting (bold or underline signals a class). For each give the class name as the manual states it, the formatting the manual ties to that class (or none), a quote and the node_id it came from. Give order_of_use if the manual states one. If the manual states no rules, return no methods, status UNRESOLVED and the reason.
"""
