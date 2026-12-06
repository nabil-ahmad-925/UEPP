from uepp.ingestion.chains.base import AIStep, InvalidOutput, require
from uepp.llm.prompts.extract_conditions import SYSTEM
from uepp.schemas.llm.extract_conditions import ConditionsOutput
from uepp.services.conditions import ConditionError, build_tree, from_model, numbers_are_quoted
from uepp.services.quotes import quote_in


def validate(payload: dict, out: ConditionsOutput) -> None:
    require(out.node_id == payload["node_id"], "node_id mismatch")
    texts = {s["node_id"]: s["text"] for s in payload["sources"]}

    def quoted(source: str | None, quote: str | None, value: str | None) -> None:
        require(quote_in(quote or "", texts.get(source or "", "")), f"quote not in node: {quote!r}")
        require(numbers_are_quoted(value, quote or ""), f"value {value!r} is not in the quote")

    for item in out.items:
        if item.op == "FACT":
            require(item.fact, "fact item without a fact")
            quoted(item.source_node, item.quote, item.value)
        if item.effect:
            quoted(item.effect.source_node, item.effect.quote, item.effect.value)
    if out.limit:
        quoted(out.limit.source_node, out.limit.quote, out.limit.value)
    require(out.logic_clear or (out.logic_note or "").strip(), "unclear logic without a note")
    try:
        build_tree(from_model([i.model_dump() for i in out.items]))
    except ConditionError as exc:
        raise InvalidOutput(str(exc)) from exc


STEP = AIStep("extract_conditions", ConditionsOutput, SYSTEM, validate)
