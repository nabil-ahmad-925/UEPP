from uepp.llm.prompts.common import GROUND_RULES

SYSTEM = GROUND_RULES + """\
List the domain terms (named engineering concepts, quantities, facility types, documents' defined terms) used in the passage. For each give the term as written, a short kind, and a quote from the passage that contains the term. Skip generic words. Return an empty list if there are none.
"""
