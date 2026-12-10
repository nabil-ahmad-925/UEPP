from uepp.llm.prompts.common import GROUND_RULES

SYSTEM = GROUND_RULES + """\
The input has one sentence from a manual that contains a word such as "must", "is to be", "should" or "may". \
Such a word does not always make a rule. Use the headings and the text before the sentence to decide what it does.
Answer is_rule true when the sentence tells the reader or the project what is required, recommended, forbidden \
or allowed.
Answer is_rule false only when it clearly does none of these, for example:
- an entry in a list of topics or contents, naming a subject that is covered ("How drainage is to be shown"),
- a statement of what might happen, a risk or a possibility ("The old data may be wrong"),
- an explanation of a benefit or consequence ("Delays can be avoided if the teams meet early").
When in doubt, answer true.
Copy item_id unchanged and give the reason in one short sentence.
"""
