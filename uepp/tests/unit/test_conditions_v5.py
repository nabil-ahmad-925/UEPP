"""V5 F02 and Section 10.2: condition trees. Wording is shortened from the V5 lane-width example."""
import pytest

from tests.fixtures.fakes import FakeLLM, condition, conditions
from uepp.config.settings import AppConfig
from uepp.ingestion.chains import extract_conditions
from uepp.ingestion.chains.base import ask_model
from uepp.services.conditions import ConditionError, build_tree, from_model, mark_judgment

TEXT = ("On conventional State highways with posted speeds less than or equal to 40 miles per hour, "
        "in urban areas or rural towns, the lane width may be 11 feet. For a 2-lane conventional State highway "
        "that connects to a freeway within an interchange the lane width shall be 12 feet. For a multilane State "
        "highway that connects to a freeway the outer most lane shall be 12 feet.")
PATTERN = AppConfig().ingestion["judgment_pattern"]


def fact(item_id, parent, name, quote, **kw):
    return condition(item_id, parent, fact=name, quote=quote, source="n", **kw)


def effect(quote, value="12", applies_to="lane width"):
    return {"description": "wider lane", "value": value or "", "unit": "feet", "applies_to": applies_to,
            "source_node": "n", "quote": quote}


def lane_width():
    freeway = "connects to a freeway"
    return [
        condition("root", op="ALL"),
        fact("speed", "root", "posted_speed", "less than or equal to 40 miles per hour", compare="<=", value="40"),
        condition("place", "root", op="ANY"),
        fact("urban", "place", "place_type", "urban areas", value="urban area"),
        fact("rural", "place", "place_type", "rural towns", value="rural town"),
        condition("kinds", "root", op="ANY"),
        condition("two", "kinds", op="ALL", branch="two_lane"),
        fact("two_f", "two", "lane_configuration", "2-lane conventional State highway"),
        condition("two_u", "two", op="UNLESS", effect=effect("the lane width shall be 12 feet")),
        fact("two_c", "two_u", "connects_to_freeway", freeway, role="condition"),
        condition("multi", "kinds", op="ALL", branch="multilane"),
        fact("multi_f", "multi", "lane_configuration", "multilane State highway"),
        condition("multi_u", "multi", op="UNLESS",
                  effect=effect("the outer most lane shall be 12 feet", applies_to="outermost lane")),
        fact("multi_c", "multi_u", "connects_to_freeway", freeway, role="condition"),
        fact("multi_w", "multi_u", "lane_position", "the outer most lane", role="effect_when", value="outermost"),
    ]


def keys(tree):
    if isinstance(tree, dict):
        return set(tree) | {k for v in tree.values() for k in keys(v)}
    return {k for v in tree for k in keys(v)} if isinstance(tree, list) else set()


def test_nested_exception_attaches_to_one_branch():
    tree = build_tree(from_model(lane_width()))
    two, multi = tree["items"][2]["items"]
    assert (two["branch"], multi["branch"]) == ("two_lane", "multilane")
    assert two["items"][1]["condition"]["fact"] == "connects_to_freeway"
    assert "effect_when" not in two["items"][1]
    assert multi["items"][1]["effect_when"]["value"] == "outermost"
    assert multi["items"][1]["effect"]["applies_to"] == "outermost lane"


def test_no_condition_state_can_be_stored():
    items = [{**i, "state": "satisfied", "status": "available"} for i in from_model(lane_width())]
    assert not {"state", "status", "tree_result"} & keys(build_tree(items))


@pytest.mark.parametrize("items", [
    [condition("r", op="ALL")],                                                     # group without children
    [condition("r", op="UNLESS", effect=None), condition("c", "r", role="condition", fact="x")],  # no effect
    [condition("r", op="UNLESS", effect=effect("q")), condition("a", "r", fact="x")],             # no condition
    [condition("r", op="ALL"), condition("a", "r", fact="x", role="effect_when")],
    [condition("r", op="ALL"), condition("a", "r", fact="x"), condition("b", "c", op="ANY"),
     condition("c", "b", op="ANY")],                                                # cycle
])
def test_malformed_trees_are_rejected(items):
    with pytest.raises(ConditionError):
        build_tree(from_model(items))


def run(output):
    llm = FakeLLM(lambda step, p: output)
    step = extract_conditions.STEP
    payload = {"node_id": "n", "sources": [{"node_id": "n", "text": TEXT}]}
    return ask_model(step, llm.structured(step.name, step.schema), payload)


def test_valid_output_passes_the_chain():
    assert run(conditions("n", lane_width())).output


@pytest.mark.parametrize("output,problem", [
    (conditions("n", [fact("a", None, "posted_speed", "posted speeds", value="45")]), "not in the quote"),
    (conditions("n", [fact("a", None, "x", "words that are absent")]), "quote not in node"),
    (conditions("n", limit=effect("the lane width may be 11 feet", value="10")), "not in the quote"),
    (conditions("n", logic_clear=False), "without a note"),
])
def test_invented_values_and_quotes_are_rejected(output, problem):
    result = run(output)
    assert result.output is None and problem in result.error


@pytest.mark.parametrize("quote,expected", [
    ("Widen the shoulder where practical.", True),
    ("Use engineering judgment for the taper.", True),
    ("A barrier is added if warranted.", True),
    ("The speed is 40 miles per hour.", False),
])
def test_judgment_wording_is_flagged_by_code(quote, expected):
    assert mark_judgment(from_model([fact("a", None, "x", quote)]), PATTERN)[0]["judgment_required"] is expected
