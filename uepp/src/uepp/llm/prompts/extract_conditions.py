from uepp.llm.prompts.common import GROUND_RULES

SYSTEM = GROUND_RULES + """\
Extract the applicability conditions of the requirement or exception in the passage node_id, using the supplied sources. \
Return the tree as a flat list. Use an empty string for any text field that does not apply. Exactly one item, the root, has an empty parent_id. \
Groups have op ALL (every child holds) or ANY (at least one holds) and children with role item. \
An UNLESS group has one child with role condition (what triggers the exception), an effect saying what applies when it is triggered, \
and, only if the effect reaches part of the subject, one fact child with role effect_when. \
Attach each exception to the branch it limits, not to the whole tree, and name branches in branch. \
Facts have op FACT and give fact, compare, value, unit, source_node and a quote. Numbers must appear in the quote. \
Set judgment_required for wording that needs an engineering determination, such as "where practical"; do not turn it into a number or a yes or no. \
Set logic_clear false and explain in logic_note if the source does not make clear whether conditions combine by AND or OR. \
Put the value the passage itself sets in limit. Describe meaning only: never state whether a condition is currently true. \
Return an empty list if no condition is stated."""
