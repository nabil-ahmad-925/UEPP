from uepp.llm.prompts.common import GROUND_RULES

SYSTEM = GROUND_RULES + """\
The terms in the group refer to one concept. Propose its canonical name. The name must appear in one of the quotes you return. List as aliases only terms from the group. Quote the source for the name and for each alias. Give a one-sentence description and the properties of the concept (such as quantities or attributes) using only what the sources say; leave them empty if the sources say nothing.
"""
