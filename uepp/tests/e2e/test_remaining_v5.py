"""Analysis level, pair signals, review events, automatic start, search text and run errors."""
from fastapi.testclient import TestClient

from tests.e2e.test_ingestion import ingest, read, token
from tests.sql import sql_connection
from tests.fixtures.fakes import FakeLLM
from tests.fixtures.pdfs import manual
from uepp.core.tenant import PUBLIC_TENANT, Scope
from uepp.ingestion.runner import run_ingestion
from uepp.main_ingestion import create_app
from uepp.services.analysis_service import in_sections, promote_sections
from uepp.services.document_service import register_document
from uepp.services.review_service import build_qa_queue, record_review
from uepp.core.tenant import Principal


def rows(services, sql):
    with sql_connection(services) as conn:
        return conn.execute(sql).fetchall()


def test_section_matching_respects_boundaries():
    assert all(in_sections(s, ["203"]) for s in ("203", "203.1", "203.1(2)", "203-1"))
    assert not in_sections("2030.1", ["203"]) and not in_sections(None, ["203"])
    assert in_sections("9", None)


def test_only_chosen_sections_are_analysed_until_promoted(services):
    principal = Principal("client-a", "alice")
    doc = register_document(services, principal, manual(), title="M", file_name="m.pdf", visibility="public",
                            full_sections=["203.4"])
    scope = Scope(PUBLIC_TENANT)
    assert run_ingestion(services, scope, doc["run_id"]).status == "complete"
    nodes = {n["node_id"]: n for n in read(services, PUBLIC_TENANT, doc["document_id"])[0]}
    full = {i for i, n in nodes.items() if n["analysis_level"] == "full"}
    assert full and full != set(nodes)
    assert all(n["section_number"].startswith("203.4") for i, n in nodes.items() if i in full)
    assert all(n["role"] or n["kind"] == "heading" for n in nodes.values())   # every node is still indexed

    def touches_full(table):
        return [{str(p["source_node_id"]), str(p["target_node_id"])} & full for p in rows(services, table)]

    first_pairs = rows(services, "SELECT * FROM candidate_pairs ORDER BY pair_id")
    assert first_pairs and all(touches_full("SELECT * FROM candidate_pairs"))
    assert {str(r["node_id"]) for r in rows(services, "SELECT * FROM applicability_rules")} <= full
    first_links = rows(services, "SELECT * FROM relationships ORDER BY relationship_id")

    services.llm = FakeLLM()
    assert promote_sections(services, scope, doc["run_id"], ["203.1"]) > 0
    assert run_ingestion(services, scope, doc["run_id"]).status == "complete"
    assert {s for s, _ in services.llm.calls} <= {
        "classify_pair", "verify_relationship_reasoning", "extract_conditions", "detect_potential_conflicts"}
    later_pairs = rows(services, "SELECT * FROM candidate_pairs ORDER BY pair_id")
    later_links = rows(services, "SELECT * FROM relationships ORDER BY relationship_id")
    assert len(later_pairs) > len(first_pairs) and all(p in later_pairs for p in first_pairs)
    assert all(r in later_links for r in first_links)             # a later pass only adds rows


def test_structure_and_class_signals(services):
    ingest(services, "client-a")
    signals = [p["signals"] for p in rows(services, "SELECT signals FROM candidate_pairs")]
    # A section is one node now, and a heading-only parent joins its first sub-section, so neighbours are paired.
    assert {"parent_child", "sibling_section"} & {s.get("structure") for s in signals}
    rule_pairs = rows(services, """SELECT n.clean_text FROM candidate_pairs p JOIN source_nodes n
        ON n.node_id IN (p.source_node_id, p.target_node_id)
        WHERE jsonb_exists(p.signals, 'requirement_class') AND n.clean_text LIKE '%text marks%'""")
    assert rule_pairs  # a classified clause is paired with the passage that states its class


def test_review_events_are_written_only_when_someone_acts(services):
    doc, _ = ingest(services, "client-a")
    assert rows(services, "SELECT * FROM review_events") == []
    scope = Scope(PUBLIC_TENANT)
    queue = build_qa_queue(services, scope, doc["document_id"])
    assert queue
    item = queue[0]
    record_review(services, scope, doc["document_id"], kind=item["kind"], subject_id=item["subject_id"],
                  reviewer="engineer", outcome="accepted")
    saved = rows(services, "SELECT * FROM review_events")
    assert [(r["reviewer"], r["outcome"], r["status"]) for r in saved] == [("engineer", "accepted", "reviewed")]
    assert item not in build_qa_queue(services, scope, doc["document_id"])


def test_search_text_carries_headings_and_table_headers(services):
    doc, _ = ingest(services, "client-a")
    nodes = read(services, PUBLIC_TENANT, doc["document_id"])[0]
    table = next(n for n in nodes if n["kind"] == "table")
    stored = services.bm25.rows[table["node_id"]]["text"]
    assert f"Table {table['table_label']} | Index | Subject" in stored and stored.endswith(table["clean_text"])
    body = next(n for n in nodes if "Freeway ramps should" in n["clean_text"])
    assert "Design Speed > Freeways" in services.bm25.rows[body["node_id"]]["text"]
    assert "Design Speed" not in body["clean_text"]


def upload(client, services, **data):
    return client.post("/documents", files={"file": ("m.pdf", manual(), "application/pdf")},
                       data={"title": "M", **data}, headers=token(services, "client-a"))


def test_upload_starts_ingestion_and_a_duplicate_does_not(services):
    with TestClient(create_app(services)) as client:
        first = upload(client, services, full_sections="203.1, 203.4")
        assert first.status_code == 201, first.text
        run_id = first.json()["run_id"]
        status = client.get(f"/runs/{run_id}", headers=token(services, "client-a")).json()
        assert status["status"] == "complete"
        calls = len(services.llm.calls)
        assert upload(client, services).status_code == 200 and len(services.llm.calls) == calls
    assert rows(services, "SELECT full_sections FROM ingestion_runs")[0]["full_sections"] == ["203.1", "203.4"]


def test_running_run_gives_409_and_errors_hide_details(services):
    services.bm25.fail = True
    with TestClient(create_app(services)) as client:
        created = upload(client, services).json()
        headers = token(services, "client-a")
        status = client.get(f"/runs/{created['run_id']}", headers=headers).json()
        assert status["status"] == "failed"
        assert status["error"] == "ConnectionError (details are in the server log)"
        with sql_connection(services) as conn:
            conn.execute("UPDATE ingestion_runs SET status = 'running', updated_at = now()")
        url = f"/documents/{created['document_id']}/ingest"
        busy = client.post(url, headers=headers)
        assert (busy.status_code, busy.json()["error"]["code"]) == (409, "conflict")
        with sql_connection(services) as conn:
            conn.execute("UPDATE ingestion_runs SET updated_at = now() - interval '1 day'")
        services.bm25.fail = False
        assert client.post(url, headers=headers).status_code == 202   # a stale run can be taken over


def test_documents_list_and_node_pages(services):
    with TestClient(create_app(services)) as client:
        headers = token(services, "client-a")
        created = upload(client, services).json()
        listed = client.get("/documents", headers=headers).json()
        assert [d["document_id"] for d in listed] == [created["document_id"]]
        assert listed[0]["run"]["status"] == "complete"

        url = f"/documents/{created['document_id']}/nodes"
        everything = client.get(url, headers=headers).json()
        assert everything["total"] == len(everything["nodes"]) > 2
        assert [n["ordinal"] for n in everything["nodes"]] == sorted(n["ordinal"] for n in everything["nodes"])

        page = client.get(url, params={"offset": 1, "limit": 1}, headers=headers).json()
        assert page["total"] == everything["total"] and page["nodes"] == everything["nodes"][1:2]
        assert client.get(url, params={"q": "zzz-not-there"}, headers=headers).json()["total"] == 0
        assert client.get(url, params={"limit": 0}, headers=headers).status_code == 422
        # another client sees neither the list nor the nodes
        other = token(services, "client-b")
        assert client.get("/documents", headers=other).json() == []
        assert client.get(url, headers=other).status_code == 404


def test_review_pages_list_concepts_rules_relationships_and_gaps(services):
    with TestClient(create_app(services)) as client:
        headers = token(services, "client-a")
        document_id = upload(client, services).json()["document_id"]
        base = f"/documents/{document_id}"

        def get(path, **params):
            response = client.get(base + path, params=params, headers=headers)
            assert response.status_code == 200, response.text
            return response.json()

        concepts = get("/concepts")
        assert concepts["total"] == len(concepts["items"]) and concepts["total"] > 0
        first = concepts["items"][0]
        assert first["canonical_name"] and isinstance(first["aliases"], list) and first["mentions"] > 0
        assert get(f"/concepts/{first['concept_id']}")[0]["quote"]
        assert get("/concepts", q="zzz-not-there")["total"] == 0

        clauses = get("/clauses")
        assert clauses["total"] > 0 and "view" in clauses["facets"]
        for view in clauses["facets"]["view"]:
            assert get("/clauses", view=view)["total"] == clauses["facets"]["view"][view]

        relationships = get("/relationships")
        assert relationships["total"] == sum(relationships["facets"]["type"].values())
        for item in relationships["items"]:
            assert item["source_text"] and item["target_text"]
        if relationships["facets"]["type"]:
            kind = next(iter(relationships["facets"]["type"]))
            assert all(i["type"] == kind for i in get("/relationships", type=kind)["items"])

        gaps = get("/gaps")
        assert gaps["total"] == sum(gaps["facets"]["kind"].values())

        # another client sees none of it
        other = token(services, "client-b")
        for path in ("/concepts", "/clauses", "/relationships", "/gaps"):
            assert client.get(base + path, headers=other).status_code == 404
