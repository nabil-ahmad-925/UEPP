import pytest

from tests.fixtures.fakes import FakeLLM
from uepp.ingestion.chains import classify_node_role
from uepp.ingestion.chains.base import ask_model
from uepp.llm.factory import ConfigLLMFactory
from uepp.services import relationship_service as relations
from uepp.services.concept_service import group_terms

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
