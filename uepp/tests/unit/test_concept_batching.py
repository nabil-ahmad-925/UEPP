"""Concept questions are asked many items per call; shared passages are sent once."""
from types import SimpleNamespace

from tests.fixtures.fakes import FakeLLM
from uepp.config.settings import AppConfig
from uepp.ingestion.batching import ask_in_batches
from uepp.ingestion.chains import propose_canonical_names as names
from uepp.ingestion.context import StageContext
from uepp.services.concept_service import relation_candidates


def payload(i):
    return {"group_id": f"g{i}", "terms": ["speed"], "sources": [{"node_id": "n1", "text": "design speed"}]}


def ask(llm, payloads, size):
    ctx = StageContext(SimpleNamespace(llm=llm, config=AppConfig()), {}, None, "3a")
    return ctx, ask_in_batches(ctx, names.STEP, names.BATCH_STEP, payloads, "group_id", size)


def steps(llm):
    return [step for step, _ in llm.calls]


def test_items_are_batched_and_a_shared_passage_is_sent_once():
    llm = FakeLLM()
    _, results = ask(llm, [payload(i) for i in range(25)], 10)
    assert steps(llm) == ["propose_canonical_names_batch"] * 3
    assert all(p["passages"] == {"n1": "design speed"} for _, p in llm.calls)
    assert all(item["sources"] == ["n1"] for _, p in llm.calls for item in p["items"])
    assert [r.output.group_id for r in results] == [f"g{i}" for i in range(25)]


def test_only_an_item_with_a_bad_answer_is_asked_again():
    def invent_a_quote(step, p):
        if step == "propose_canonical_names_batch":
            good = {"canonical_name": "speed", "aliases": [], "description": "", "properties": [],
                    "quotes": [{"node_id": "n1", "quote": "design speed"}]}
            bad = {**good, "quotes": [{"node_id": "n1", "quote": "not in the text"}]}
            return {"results": [{**good, "group_id": "g0"}, {**bad, "group_id": "g1"}]}   # g2 is missing

    llm = FakeLLM(invent_a_quote)
    ctx, results = ask(llm, [payload(i) for i in range(3)], 10)
    assert sorted(p["group_id"] for s, p in llm.calls if s == "propose_canonical_names") == ["g1", "g2"]
    assert all(r.output for r in results) and ctx.gaps == []


def test_a_batch_size_of_one_asks_one_item_per_call():
    llm = FakeLLM()
    ask(llm, [payload(i) for i in range(3)], 1)
    assert steps(llm) == ["propose_canonical_names"] * 3


def test_pairs_that_share_only_a_stop_word_are_not_compared():
    group = lambda key: {"key": key, "keys": [key]}
    found = relation_candidates([group("right of way"), group("list of sheet"), group("way map")], [], 500)
    assert [(a["key"], b["key"]) for a, b in found] == [("right of way", "way map")]


def test_search_copy_drops_rows_of_nodes_that_no_longer_exist():
    from tests.fixtures.fakes import MemoryBM25
    from uepp.services.index_service import build_bm25_index

    def node(node_id, document_id="d1"):
        return {"node_id": node_id, "document_id": document_id, "edition": "e", "section_path": [],
                "kind": "paragraph", "clean_text": f"text {node_id}"}

    class Services:
        bm25 = MemoryBM25()

    build_bm25_index(Services, "t", [node("a"), node("b"), node("c"), node("x", "d2")])
    build_bm25_index(Services, "t", [node("a"), node("c")])   # re-run of d1 produced fewer nodes
    assert sorted(Services.bm25.rows) == ["a", "c", "x"]
