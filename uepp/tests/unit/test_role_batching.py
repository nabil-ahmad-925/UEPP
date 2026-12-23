"""Node roles are asked many nodes per call; a bad batch falls back to one node per call."""
from types import SimpleNamespace

from tests.fixtures.fakes import FakeLLM
from uepp.config.settings import AppConfig
from uepp.ingestion.context import StageContext
from uepp.ingestion.stages.stage2_segment import add_roles


def make_nodes(count, headings=0):
    base = {"clean_text": "text", "section_path": [], "table_label": None, "header_context": None}
    rows = [{**base, "node_id": f"n{i}", "kind": "paragraph"} for i in range(count)]
    return rows + [{**base, "node_id": f"h{i}", "kind": "heading"} for i in range(headings)]


def make_ctx(llm, batch_size):
    config = AppConfig()
    config.models = {**config.models, "role_batch_size": batch_size, "answer_cache": False}   # no database here
    return StageContext(SimpleNamespace(llm=llm, config=config), {}, None, "2")


def calls_for(llm, step):
    return [p for s, p in llm.calls if s == step]


def test_nodes_are_sent_in_batches_and_headings_are_not_sent():
    llm, nodes = FakeLLM(), make_nodes(45, headings=3)
    add_roles(make_ctx(llm, 20), nodes)
    assert sorted(len(p["nodes"]) for p in calls_for(llm, "classify_node_roles")) == [5, 20, 20]
    assert not calls_for(llm, "classify_node_role")
    assert all(n["role"] == "requirement" for n in nodes if n["kind"] != "heading")
    assert all(n["role"] is None for n in nodes if n["kind"] == "heading")


def test_a_batch_with_a_missing_node_is_asked_again_one_node_at_a_time():
    def override(step, payload):
        if step == "classify_node_roles" and payload["batch_id"] == "n0":
            return {"roles": [{"node_id": "n0", "role": "note"}]}   # the other nodes are missing
        return None

    llm, ctx_nodes = FakeLLM(override), make_nodes(4)
    ctx = make_ctx(llm, 4)
    add_roles(ctx, ctx_nodes)
    assert len(calls_for(llm, "classify_node_roles")) == 2          # asked twice: the answer was invalid, retried once
    assert sorted(p["node_id"] for p in calls_for(llm, "classify_node_role")) == ["n0", "n1", "n2", "n3"]
    assert all(n["role"] == "requirement" for n in ctx_nodes)
    assert ctx.gaps == []                                            # nothing was lost, so no gap


def test_a_batch_size_of_one_asks_one_node_per_call():
    llm, nodes = FakeLLM(), make_nodes(3)
    add_roles(make_ctx(llm, 1), nodes)
    assert not calls_for(llm, "classify_node_roles")
    assert len(calls_for(llm, "classify_node_role")) == 3
    assert all(n["role"] == "requirement" for n in nodes)


def test_a_node_that_stays_invalid_becomes_a_gap_with_no_role():
    def override(step, payload):
        if step == "classify_node_role" and payload["node_id"] == "n1":
            return {"node_id": "wrong", "role": "note"}
        return None

    nodes, llm = make_nodes(3), None
    llm = FakeLLM(lambda s, p: {"roles": []} if s == "classify_node_roles" else override(s, p))
    ctx = make_ctx(llm, 10)
    add_roles(ctx, nodes)
    assert [n["role"] for n in nodes] == ["requirement", None, "requirement"]
    assert [g.subject_id for g in ctx.gaps] == ["n1"]
