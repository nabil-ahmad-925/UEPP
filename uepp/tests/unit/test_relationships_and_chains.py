import pytest

from tests.fixtures.fakes import FakeLLM
from uepp.ingestion.chains import classify_node_role
from uepp.ingestion.chains.base import ask_model
from uepp.llm.factory import ConfigLLMFactory
from uepp.services import relationship_service as relations
from uepp.services.concept_service import different_codes, group_terms, is_reference, list_introductions, with_introductions

YES = {"type_ok": "yes", "direction_ok": "yes", "scope_ok": "yes", "conditions_ok": "yes", "reason": "-",
       "evidence_sufficiency": "sufficient"}


@pytest.mark.parametrize("kind,basis,verification,expected", [
    ("DEPENDS_ON", "explicit_wording", YES, "SOURCE_DEFINED"),
    ("DEPENDS_ON", "inferred", YES, "EVIDENCE_SUPPORTED_INFERENCE"),
    ("DEPENDS_ON", "unsupported", YES, "DISCOVERY_CANDIDATE"),
    ("DEPENDS_ON", "inferred", {**YES, "direction_ok": "no"}, "DISCOVERY_CANDIDATE"),
    ("DEPENDS_ON", "inferred", {**YES, "scope_ok": "unclear"}, "DISCOVERY_CANDIDATE"),
    ("DEPENDS_ON", "inferred", None, "UNRESOLVED"),
    ("RELATED_TOPIC", "explicit_wording", YES, "DISCOVERY_CANDIDATE"),
    ("POTENTIAL_CONFLICT", "explicit_wording", YES, "UNRESOLVED"),
])
def test_evidence_status(kind, basis, verification, expected):
    assert relations.assign_evidence_status(kind, basis, verification, "why")[0] == expected


def test_quote_must_exist_in_the_cited_node():
    node = {"clean_text": "Width depends on the design speed."}
    assert relations.validate_quote_in_source(node, "depends on  the design speed")
    assert not relations.validate_quote_in_source(node, "depends on the posted speed")
    assert not relations.validate_quote_in_source(node, "")


def test_chain_is_no_stronger_than_its_weakest_link():
    def edge(i, a, b, status, usable=True):
        return {"relationship_id": i, "source_id": a, "target_id": b, "type": "DEPENDS_ON", "source_kind": "node",
                "target_kind": "node", "evidence_status": status, "usable_for_governing": usable}

    edges = [edge("1", "a", "b", "SOURCE_DEFINED"), edge("2", "b", "c", "EVIDENCE_SUPPORTED_INFERENCE"),
             edge("3", "c", "d", "DISCOVERY_CANDIDATE", usable=False)]
    found = relations.build_dependency_chains(edges, ["DEPENDS_ON"], {"1"}, {"max_length": 5, "max_chains": 10})
    assert found == [{"node_ids": ["a", "b", "c"], "relationship_ids": ["1", "2"],
                      "strength": "EVIDENCE_SUPPORTED_INFERENCE"}]


def test_distinct_sight_distances_are_not_grouped():
    mentions = [{"text": t, "quote": t, "node_id": "n"} for t in (
        "stopping sight distance", "Stopping Sight Distances", "passing sight distance", "decision sight distance")]
    assert len(group_terms(mentions, 0.92)) == 3


def test_names_with_different_codes_are_not_grouped():
    mentions = [{"text": t, "quote": t, "node_id": "n"} for t in (
        "Standard Plan A10C", "Standard Plan A10E", "Standard Plans A10E", "Section 1-2", "Section 2-1")]
    assert [g["keys"] for g in group_terms(mentions, 0.92)] == [
        ["section 1 2"], ["section 2 1"], ["standard plan a10c"], ["standard plan a10e"]]
    assert different_codes(["standard plan a10c"], ["standard plan a10e"])
    assert not different_codes(["standard plan a10c"], ["a10c"])
    assert not different_codes(["standard plan"], ["standard plan a10c"])


def ask(llm, node_id):
    step = classify_node_role.STEP
    return ask_model(step, llm.structured(step.name, step.schema), {"node_id": node_id, "text": node_id})


def test_invalid_output_retries_once_then_reports():
    llm = FakeLLM(lambda step, p: {"node_id": "wrong", "role": "note"} if p["node_id"] == "bad" else None)
    results = [ask(llm, "good"), ask(llm, "bad")]
    assert results[0].output.role == "requirement"
    assert results[1].output is None and "mismatch" in results[1].error
    assert [p["node_id"] for _, p in llm.calls].count("bad") == 2
    assert [p["node_id"] for _, p in llm.calls].count("good") == 1


def test_unparsable_then_valid():
    attempts = []

    def override(step, p):
        attempts.append(1)
        return "unparsable" if len(attempts) == 1 else None

    assert ask(FakeLLM(override), "n").output


def test_provider_errors_are_not_swallowed():
    def override(step, p):
        raise ConnectionError("down")

    with pytest.raises(ConnectionError):
        ask(FakeLLM(override), "n")


def test_fallback_is_one_tier_up(monkeypatch):
    from uepp.config.settings import AppConfig

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    factory = ConfigLLMFactory(AppConfig().models)
    from uepp.schemas.llm.classify_node_role import NodeRoleOutput

    small = factory.structured("classify_node_role", NodeRoleOutput)
    assert len(small.fallbacks) == 1
    assert not hasattr(factory.structured("classify_pair", NodeRoleOutput), "fallbacks")


def test_a_list_item_is_shown_with_the_passage_that_introduces_its_list():
    def node(i, kind, text):
        return {"node_id": f"n{i}", "document_id": "d", "ordinal": i, "kind": kind, "clean_text": text}

    nodes = [node(1, "paragraph", "The types of plans are:"), node(2, "list_item", "Layouts"),
             node(3, "list_item", "Profiles"), node(4, "paragraph", "Other text."), node(5, "list_item", "Loose")]
    introductions = list_introductions(nodes)
    assert introductions == {"n2": "n1", "n3": "n1"}
    texts = {n["node_id"]: n["clean_text"] for n in nodes}
    shown = with_introductions([{"node_id": "n3", "text": "Profiles"}], introductions, texts)
    assert shown == [{"node_id": "n3", "text": "Profiles", "introduced_by": "n1"},
                     {"node_id": "n1", "text": "The types of plans are:"}]


def test_a_pointer_to_another_place_is_not_a_concept():
    assert all(map(is_reference, ("Section 2-1.2", "section 2.6", "Table 9.1A", "Chapter 1")))
    assert not any(map(is_reference, ("Standard Plan A10C", "cross section", "Section 4 lines", "Plan Preparation")))


def test_neighbouring_concepts_and_a_tables_rows_are_paired():
    from collections import defaultdict
    from uepp.services.relationship_service import add_neighbour_signals

    def node(i, number, kind="concept", label=None):
        return {"node_id": f"n{i}", "document_id": "d", "ordinal": i, "kind": kind, "section_number": number,
                "table_label": label}

    nodes = [node(1, "203.1"), node(2, "203.1(1)"), node(3, "203.1(2)"), node(4, "203.1(2)"),
             node(5, "203.1(2)", "table_row", "9.1"), node(6, "203.1(2)", "table_row", "9.1"),
             node(7, "203.4"), node(8, None)]
    signals = defaultdict(dict)

    def pair(a, b):
        return signals[tuple(sorted((a, b)))]

    add_neighbour_signals(nodes, {"sibling_sections": True, "table_rows_per_section": 1}, pair)
    found = {k: v["structure"] for k, v in signals.items()}
    assert found == {("n1", "n7"): "sibling_section",          # 203.1 and 203.4, both under 203
                     ("n2", "n3"): "sibling_section", ("n3", "n4"): "sibling_section",
                     ("n4", "n5"): "table_in_section"}         # one row only: the limit is 1


def test_the_neighbour_signals_can_be_switched_off():
    from collections import defaultdict
    from uepp.services.relationship_service import add_neighbour_signals

    nodes = [{"node_id": "a", "document_id": "d", "ordinal": 1, "kind": "concept", "section_number": "1.1",
              "table_label": None},
             {"node_id": "b", "document_id": "d", "ordinal": 2, "kind": "concept", "section_number": "1.2",
              "table_label": None}]
    signals = defaultdict(dict)
    add_neighbour_signals(nodes, {"sibling_sections": False, "table_rows_per_section": 0},
                          lambda a, b: signals[tuple(sorted((a, b)))])
    assert not signals
