"""Whole pipeline on a synthetic manual, with scripted models and a real Postgres."""
import threading
import time

import jwt
import pytest
from fastapi.testclient import TestClient

from tests.sql import sql_connection
from tests.fixtures.fakes import FakeLLM, condition, conditions
from tests.fixtures.pdfs import Writer, manual
from uepp.repositories.clauses import select_authority_model, select_document_clauses
from uepp.repositories.concepts import select_concept_registry
from uepp.repositories.documents import select_visible_documents
from uepp.repositories.gaps import select_run_gaps
from uepp.repositories.nodes import select_document_nodes, select_index_counts, select_node_repairs
from uepp.repositories.pairs import select_pending_pairs
from uepp.repositories.relationships import select_visible_relationships
from uepp.repositories.runs import select_run
from uepp.core.errors import NotFound
from uepp.core.tenant import PUBLIC_TENANT, Principal, Scope
from uepp.ingestion.runner import run_ingestion
from uepp.main_ingestion import create_app
from uepp.services import retrieval_service
from uepp.services.document_service import register_document
from uepp.services.text_service import replay


def ingest(services, tenant, data=None, user="alice", visibility="public", title="Sample Design Manual", **kw):
    principal = Principal(tenant, user)
    doc = register_document(services, principal, data or manual(), title=title, file_name="m.pdf",
                            visibility=visibility)
    run = run_ingestion(services, Scope.for_user(principal), doc["run_id"], **kw)
    return doc, run


def owner_of(tenant, visibility="public"):
    """The tenant a document's rows are stored under."""
    return PUBLIC_TENANT if visibility == "public" else tenant


def read(services, tenant, doc_id):
    with services.db.session() as session:
        return (select_document_nodes(session, tenant, doc_id), select_document_clauses(session, tenant, doc_id))


def test_full_run(services, tenant, test_log):
    doc, run = ingest(services, tenant)
    assert (run.status, run.stage_done) == ("complete", "6")
    nodes, clauses = read(services, PUBLIC_TENANT, doc["document_id"])
    test_log("T01-edition", "title page", ("Seventh Edition", "January 2024"), (doc["edition"], doc["edition_date"]))
    with services.db.session() as session:
        mismatched = [n["node_id"] for n in nodes if replay(
            n["raw_text"], select_node_repairs(session, PUBLIC_TENANT, n["node_id"])) != n["clean_text"]]
        relationships = select_visible_relationships(session, Scope(tenant))
        counts = select_index_counts(session, PUBLIC_TENANT, doc["document_id"])
        gaps = {g["kind"] for g in select_run_gaps(session, PUBLIC_TENANT, run.run_id)}
        pairs = select_pending_pairs(session, PUBLIC_TENANT, doc["document_id"])
    test_log("T01-repairs", f"{len(nodes)} nodes", [], mismatched)
    assert any("Passing sight distance" in n["clean_text"] for n in nodes)  # logged hyphen repair

    classes = {c["clause_text"][:20]: c["requirement_class"] for c in clauses if c["class_status"] == "SOURCE_DEFINED"}
    test_log("T19-synthetic", "bold and underlined clauses in two indexes", {
        "The design speed for": "Mandatory", "Freeway ramps should": "Advisory",
        "Superelevation for c": "Mandatory", "Superelevation trans": "Advisory"}, classes)

    assert counts["nodes"] == counts["embedded"] == counts["bm25"]
    scope = Scope(tenant)
    for search in (retrieval_service.bm25, retrieval_service.vector):
        top = search(services, scope, "freeway ramps design speed 50 mph", limit=3)
        assert any("Freeway ramps should" in n["clean_text"] for n in nodes
                   if n["node_id"] in {t["node_id"] for t in top})

    references = [r for r in relationships if r["type"] == "EXPLICIT_REFERENCE"]
    assert references and all(r["evidence_status"] == "SOURCE_DEFINED" and r["evidence_quote"] for r in references)
    distinct = [r for r in relationships if r["type"] == "DISTINCT_FROM"]
    assert distinct and distinct[0]["source_kind"] == "concept"
    assert not any(r["usable_for_governing"] for r in relationships if r["type"] == "RELATED_TOPIC")
    assert all(r["source_edition"] and r["target_edition"] for r in relationships)
    assert "page_without_date" in gaps and not pairs


def test_conditions_and_conflicts_are_asked_at_the_same_time(services, tenant):
    conflicts_asked, overlapped = threading.Event(), []

    def watch(step, payload):
        if step == "detect_potential_conflicts":
            conflicts_asked.set()
        if step == "extract_conditions":
            # Only true if a conflict question is asked while this one is still waiting.
            overlapped.append(conflicts_asked.wait(timeout=2))

    services.llm = FakeLLM(watch)
    ingest(services, tenant)
    assert overlapped and all(overlapped)


def test_rerun_is_idempotent_and_duplicate_detected(services, tenant):
    doc, run = ingest(services, tenant)
    again = register_document(services, Principal(tenant, "bob"), manual(), title="x", file_name="x.pdf",
                              visibility="public")
    assert again["duplicate"] and again["document_id"] == doc["document_id"]
    calls = len(services.llm.calls)
    run_ingestion(services, Scope(tenant), run.run_id)
    assert len(services.llm.calls) == calls


def test_failed_stage_rolls_back_and_resumes(services, tenant):
    services.bm25.fail = True
    principal = Principal(tenant, "alice")
    doc = register_document(services, principal, manual(), title="M", file_name="m.pdf", visibility="public")
    scope = Scope.for_user(principal)
    with pytest.raises(ConnectionError):
        run_ingestion(services, scope, doc["run_id"])
    with services.db.session() as session:
        run = select_run(session, scope, doc["run_id"])
    assert (run.status, run.stage_done, run.failed_stage) == ("failed", "1", "2")
    assert read(services, PUBLIC_TENANT, doc["document_id"]) == ([], [])

    services.bm25.fail = False

    def fail_pairs(step, payload):
        if step == "classify_pair":
            raise TimeoutError("provider")

    services.llm = FakeLLM(fail_pairs)
    with pytest.raises(TimeoutError):
        run_ingestion(services, scope, doc["run_id"])
    services.llm = FakeLLM()
    run = run_ingestion(services, scope, doc["run_id"])
    assert run.status == "complete"
    assert {s for s, _ in services.llm.calls} <= {
        "classify_pair", "verify_relationship_reasoning", "extract_conditions", "detect_potential_conflicts"}


def test_unproven_quote_is_downgraded(services, tenant):
    def invent(step, p):
        if step == "classify_pair":
            return {"pair_id": p["pair_id"], "type": "DEPENDS_ON", "direction": "first_to_second",
                    "evidence_node_id": p["first"]["node_id"], "evidence_quote": "words that are not there",
                    "justification": "x", "conditions": [], "uncertainty": "", "confidence": 1.0}

    services.llm = FakeLLM(invent)
    doc, _ = ingest(services, tenant)
    with services.db.session() as session:
        rows = [r for r in select_visible_relationships(session, Scope(tenant)) if r["type"] == "DEPENDS_ON"]
    assert rows and all(r["evidence_status"] == "DISCOVERY_CANDIDATE" and not r["usable_for_governing"]
                        and r["doc_hash"] is None for r in rows)


def test_invented_explicit_reference_is_dropped(services, tenant):
    def invent(step, p):
        if step == "classify_pair":
            return {"pair_id": p["pair_id"], "type": "EXPLICIT_REFERENCE", "direction": "second_to_first",
                    "evidence_node_id": p["second"]["node_id"], "evidence_quote": p["second"]["text"],
                    "justification": "x", "conditions": [], "uncertainty": "", "confidence": 1.0}

    services.llm = FakeLLM(invent)
    doc, _ = ingest(services, tenant)
    with services.db.session() as session, sql_connection(services) as conn:
        rows = select_visible_relationships(session, Scope(tenant))
        dropped = conn.execute(
            "SELECT count(*) AS n FROM candidate_pairs WHERE drop_reason LIKE 'no written reference%'"
        ).fetchone()["n"]
    assert dropped
    # Only pointers that are written in the quoted sentence exist; the model's invented ones were dropped.
    written = ("Index 203.1", "Table 9.1A", "Table 9.1B")
    assert all(any(w in r["evidence_quote"] for w in written) for r in rows if r["type"] == "EXPLICIT_REFERENCE")


def test_written_references_are_recorded_whatever_the_model_says(services):
    def topical_only(step, p):
        if step == "classify_pair":
            return {"pair_id": p["pair_id"], "type": "RELATED_TOPIC", "direction": "first_to_second",
                    "evidence_node_id": p["first"]["node_id"], "evidence_quote": p["first"]["text"],
                    "justification": "same subject", "conditions": [], "uncertainty": "", "confidence": 0.5}

    services.llm = FakeLLM(topical_only)
    ingest(services, "client-a")
    with services.db.session() as session:
        rows = select_visible_relationships(session, Scope("client-a"))
    node_rows = [r for r in rows if r["source_kind"] == "node"]
    references = [r for r in node_rows if r["type"] == "EXPLICIT_REFERENCE"]
    assert any(r["evidence_quote"] == "Designers should see Index 203.1 for stopping sight distance."
               for r in references)
    assert all(r["evidence_status"] == "SOURCE_DEFINED" and r["justification"]
               and r["evidence_sufficiency"] == "sufficient" for r in references)
    # A reference with no real dependency stays a reference: nothing stronger is created from it.
    assert {r["type"] for r in node_rows} == {"EXPLICIT_REFERENCE", "CLASSIFIED_AS", "RELATED_TOPIC"}


def test_a_reference_outside_the_pair_budget_is_still_recorded(services):
    services.config.budgets["pairs"]["max_pairs_per_document"] = 0
    ingest(services, "client-a")
    with services.db.session() as session:
        types = {r["type"] for r in select_visible_relationships(session, Scope("client-a"))
                 if r["source_kind"] == "node"}
    assert types == {"EXPLICIT_REFERENCE", "CLASSIFIED_AS"}  # both are made by code, not from the budget


def test_conflicting_evidence_keeps_both_passages_and_is_unresolved(services):
    def script(step, p):
        if step == "classify_pair":
            return {"pair_id": p["pair_id"], "type": "DEPENDS_ON", "direction": "first_to_second",
                    "evidence_node_id": p["first"]["node_id"], "evidence_quote": p["first"]["text"],
                    "justification": "x", "conditions": [], "uncertainty": "", "confidence": 0.9}
        if step == "verify_relationship_reasoning" and p["other_passages"]:
            return {"relationship_id": p["relationship_id"], "type_ok": "yes", "direction_ok": "yes",
                    "scope_ok": "yes", "conditions_ok": "yes", "reason": "disagrees",
                    "evidence_sufficiency": "conflicting",
                    "conflicting_node_id": p["other_passages"][0]["node_id"]}

    services.llm = FakeLLM(script)
    ingest(services, "client-a")
    with services.db.session() as session:
        rows = [r for r in select_visible_relationships(session, Scope("client-a"))
                if r["evidence_sufficiency"] == "conflicting" and r["type"] == "DEPENDS_ON"]
    assert rows and all(r["evidence_status"] == "UNRESOLVED" and not r["usable_for_governing"]
                        and r["details"]["conflicting_node_id"] for r in rows)


def rules_and_gaps(services, run):
    with services.db.session() as session, sql_connection(services) as conn:
        rules = conn.execute("SELECT * FROM applicability_rules").fetchall()
        gaps = {g["kind"] for g in select_run_gaps(session, PUBLIC_TENANT, run.run_id)}
    return rules, gaps


def test_every_requirement_gets_a_rule_even_without_conditions(services):
    doc, run = ingest(services, "client-a")
    nodes, clauses = read(services, PUBLIC_TENANT, doc["document_id"])
    rules, _ = rules_and_gaps(services, run)
    expected = {c["node_id"] for c in clauses if c["class_status"] != "UNRESOLVED"}
    expected |= {n["node_id"] for n in nodes if n["role"] == "requirement"}
    assert {str(r["node_id"]) for r in rules} == expected
    assert all(r["tree"] == {"op": "ALL", "items": []} and not r["judgment_required"] for r in rules)


@pytest.mark.parametrize("unclear", [True, False])
def test_unclear_logic_and_judgment_wording_go_to_review(services, unclear):
    def script(step, p):
        if step == "extract_conditions":
            source = p["sources"][0]
            return conditions(p["node_id"], [condition(
                "1", fact="site", source=source["node_id"], quote=source["text"], judgment=not unclear)],
                logic_clear=not unclear, logic_note="and or or is not stated" if unclear else "")

    services.llm = FakeLLM(script)
    _, run = ingest(services, "client-a")
    rules, gaps = rules_and_gaps(services, run)
    assert run.status == "complete" and rules  # review never blocks the run
    if unclear:
        assert "condition_logic_unclear" in gaps
        assert all(r["evidence_status"] == "UNRESOLVED" and r["logic_note"] for r in rules)
    else:
        assert "judgment_required" in gaps and all(r["judgment_required"] for r in rules)


def test_a_chain_follows_the_class_to_its_table_row(services):
    doc, _ = ingest(services, "client-a")
    nodes = {n["node_id"]: n for n in read(services, PUBLIC_TENANT, doc["document_id"])[0]}
    with services.db.session() as session:
        links = [r for r in select_visible_relationships(session, Scope("client-a"))
                 if r["type"] == "CLASSIFIED_AS"]
    # The link goes to the table node; its quote is only the row that lists the clause's index.
    assert links and all(r["evidence_status"] == "SOURCE_DEFINED" and r["usable_for_governing"]
                         and nodes[r["target_id"]]["kind"] == "table"
                         and r["evidence_quote"].startswith("203.")
                         and "\n" not in r["evidence_quote"]
                         and any(nodes[r["target_id"]]["clean_text"][row["start"] : row["end"]] == r["evidence_quote"]
                                 for row in nodes[r["target_id"]]["table_json"]["rows"]) for r in links)

    def depends(step, p):
        if step == "classify_pair":
            return {"pair_id": p["pair_id"], "type": "DEPENDS_ON", "direction": "first_to_second",
                    "evidence_node_id": p["first"]["node_id"], "evidence_quote": p["first"]["text"],
                    "justification": "x", "conditions": [], "uncertainty": "", "confidence": 0.9}

    services.llm = FakeLLM(depends)
    ingest(services, "client-a", second_edition_with_rules())
    with services.db.session() as session, sql_connection(services) as conn:
        chains = conn.execute("SELECT * FROM dependency_chains").fetchall()
        kinds = {str(r["relationship_id"]): r["type"] for r in select_visible_relationships(session, Scope("client-a"))}
    assert any("CLASSIFIED_AS" in [kinds[s["relationship_id"]] for s in c["steps"]] for c in chains)


def private_manual() -> bytes:
    w = Writer()
    w.text("Private Note, Version 1", gap=0)
    w.text("1.1 Checklist", gap=28)
    w.text("Our stopping sight distance checklist should see Index 203.1.", gap=28)
    w.text("1.2 Speeds", gap=28)
    w.text("Design speed notes follow the design speed table.", gap=28)
    return w.bytes()


def no_rules(step, p):
    if step == "discover_authority_model":
        return {"document_id": p["document_id"], "edition": p["edition"], "methods": [], "order_of_use": [],
                "status": "UNRESOLVED", "unresolved_reason": "no rules stated"}


def snapshot(services, table, tenant):
    with sql_connection(services) as conn:
        return conn.execute(f"SELECT * FROM {table} WHERE tenant_id = %s ORDER BY 1, 2, 3, 4", (tenant,)).fetchall()


def test_public_standards_are_processed_once_and_shared(services):
    first, _ = ingest(services, "client-a")
    again = register_document(services, Principal("client-b", "bob"), manual(), title="x", file_name="x.pdf",
                              visibility="public")
    assert again["duplicate"] and again["document_id"] == first["document_id"]
    with services.db.session() as session:
        for scope in (Scope("client-a"), Scope("client-b")):
            assert [d["tenant_id"] for d in select_visible_documents(session, scope)] == [PUBLIC_TENANT]
            assert select_concept_registry(session, scope) and select_visible_relationships(session, scope)


def test_client_sources_stay_inside_the_client_tenant(services):
    ingest(services, "client-a")
    tables = ("concepts", "concept_aliases", "concept_evidence", "relationships")
    shared_before = {t: snapshot(services, t, PUBLIC_TENANT) for t in tables}

    services.llm = FakeLLM(no_rules)
    private, run = ingest(services, "client-b", private_manual(), user="bob", visibility="private", title="Note")
    assert run.status == "complete" and run.tenant_id == "client-b"
    # A client's document writes nothing into the shared knowledge.
    assert {t: snapshot(services, t, PUBLIC_TENANT) for t in tables} == shared_before
    with services.db.session() as session:
        for outsider in (Scope("client-a"), Scope(PUBLIC_TENANT)):
            assert private["document_id"] not in {d["document_id"] for d in select_visible_documents(session, outsider)}
            assert all(c["tenant_id"] == PUBLIC_TENANT for c in select_concept_registry(session, outsider))
            assert all(r["tenant_id"] == PUBLIC_TENANT for r in select_visible_relationships(session, outsider))
        mine = select_concept_registry(session, Scope("client-b"))
        assert any(c["tenant_id"] == "client-b" and c["public_concept_id"] for c in mine)
        # Links from the client's document to a public passage belong to the client.
        crossing = [r for r in select_visible_relationships(session, Scope("client-b")) if r["tenant_id"] == "client-b"]
        assert crossing
    assert retrieval_service.bm25(services, Scope("client-a"), "checklist", [private["document_id"]]) == []
    assert retrieval_service.bm25(services, Scope("client-b"), "checklist", [private["document_id"]])
    with pytest.raises(NotFound):
        run_ingestion(services, Scope("client-a"), run.run_id)


def second_edition() -> bytes:
    w = Writer(date="January 2025")
    w.text("Sample Design Manual, Eighth Edition", gap=0)
    w.text("Stopping sight distance differs from passing sight distance.", gap=28)
    w.text("The design speed should see Index 203.1 for superelevation.", gap=28)
    return w.bytes()


def test_a_second_edition_leaves_earlier_rows_unchanged(services):
    ingest(services, "client-a")
    tables = ("source_nodes", "relationships", "concepts", "concept_evidence", "requirement_clauses")
    before = {t: snapshot(services, t, PUBLIC_TENANT) for t in tables}
    services.llm = FakeLLM(no_rules)
    doc, run = ingest(services, "client-a", second_edition())
    assert doc["edition"] == "Eighth Edition" and run.status == "complete"
    for table in tables:
        after = snapshot(services, table, PUBLIC_TENANT)
        assert all(row in after for row in before[table]), table


def test_v5_section_9_fields_are_stored(services):
    doc, run = ingest(services, "client-a")
    nodes, clauses = read(services, PUBLIC_TENANT, doc["document_id"])
    assert run.started_at and run.finished_at
    assert all(n["section_text_hash"] and n["analysis_level"] == "full" for n in nodes)
    assert any(row["cells"][0] == "203.1" for n in nodes if n["kind"] == "table" for row in n["table_json"]["rows"])
    matched = [c for c in clauses if c["class_basis"] == "table_listing"]
    assert matched and all(c["class_source"].startswith("Table 9.1") and c["matched_subject"] for c in matched)
    assert any(c["modal_word"] == "shall" for c in matched)
    with services.db.session() as session, sql_connection(services) as conn:
        model = select_authority_model(session, PUBLIC_TENANT, doc["document_id"])
        assert model["cross_check"]["passed"] is True and "table_listing" in model["evidence_types"]
        for table in ("documents", "ingestion_runs", "document_pages", "source_nodes", "requirement_clauses",
                      "authority_models", "repair_log", "concepts", "concept_aliases", "concept_evidence",
                      "node_concepts", "candidate_pairs", "relationships"):
            runs = conn.execute(f"SELECT DISTINCT ingestion_run_id::text AS r FROM {table}").fetchall()
            expected = [run.run_id] if runs or table != "concept_aliases" else []  # aliases: tested below
            assert [r["r"] for r in runs] == expected, table
        origins = conn.execute("SELECT DISTINCT origin FROM node_concepts").fetchall()
        assert {o["origin"] for o in origins} == {"source"}
        checked = conn.execute(
            "SELECT * FROM relationships WHERE type = 'EXPLICIT_REFERENCE' LIMIT 1").fetchone()
        assert (checked["quote_verified"], checked["scope_verified"]) == ("yes", "yes")


def second_edition_with_rules() -> bytes:
    w = Writer(date="March 2025")
    w.text("Sample Design Manual, Ninth Edition", gap=0)
    w.text("Boldface text marks Mandatory standards, listed in Table 9.1A.", gap=28)
    w.text("Underlined text marks Advisory standards, listed in Table 9.1B.", gap=22)
    w.text("203.1 Design Speed", bold=True, gap=30)
    w.text("The design speed for local facilities shall be 35 mph.", bold=True, gap=22)
    w.text("The design speed sets the stopping sight distance.", gap=28)
    w.text("The superelevation follows the design speed.", gap=28)
    w.new_page()
    w.table("9.1A", ["Index", "Subject"], [[("203.1", {}), ("Local Facilities", {"bold": True})]])
    w.table("9.1B", ["Index", "Subject"], [[("203.1", {}), ("Freeways ramps", {"underline": True})]])
    return w.bytes()


def test_conditions_conflicts_and_chains_are_saved(services):
    """Scripted answers that produce the rows the other tests never create."""
    def script(step, p):
        if step == "classify_pair":
            return {"pair_id": p["pair_id"], "type": "DEPENDS_ON", "direction": "first_to_second",
                    "evidence_node_id": p["first"]["node_id"], "evidence_quote": p["first"]["text"],
                    "justification": "x", "conditions": ["new work"], "uncertainty": "", "confidence": 0.9}
        if step == "extract_conditions":
            source = p["sources"][0]
            return conditions(p["node_id"], [condition(
                "1", fact="work_type", compare="=", value="new", source=source["node_id"], quote=source["text"])])
        if step == "detect_potential_conflicts":
            side = lambda s: {"node_id": p[s]["node_id"], "quote": p[s]["text"], "date": p[s]["date"]}
            return {"pair_id": p["pair_id"], "conflict": True, "first": side("first"), "second": side("second"),
                    "reason": "different values"}

    services.llm = FakeLLM(script)
    ingest(services, "client-a")
    with sql_connection(services) as conn:
        count = lambda sql: conn.execute(sql).fetchone()["n"]
        assert count("SELECT count(*) AS n FROM applicability_rules WHERE evidence_status <> 'UNRESOLVED'")
        assert count("SELECT count(*) AS n FROM relationships WHERE type = 'POTENTIAL_CONFLICT' "
                     "AND evidence_status = 'UNRESOLVED' AND NOT usable_for_governing")
        chain = conn.execute("SELECT * FROM dependency_chains LIMIT 1").fetchone()
    assert chain and chain["start_node_id"] and len(chain["steps"]) >= 2
    assert len(chain["source_editions"]) == len(chain["steps"]) + 1


def test_merged_terms_are_saved_as_aliases(services):
    def merge(step, p):
        if step == "classify_group_relation":
            quotes = [{"node_id": p[s]["sources"][0]["node_id"], "quote": p[s]["sources"][0]["text"]}
                      for s in ("first", "second")]
            return {"group_id": p["group_id"], "relation": "ALIAS", "parent": "not_applicable",
                    "reason": "same", "quotes": quotes}

    services.llm = FakeLLM(merge)
    doc, run = ingest(services, "client-a")
    with sql_connection(services) as conn:
        aliases = conn.execute("SELECT * FROM concept_aliases").fetchall()
    assert aliases and all(str(a["document_id"]) == doc["document_id"] and a["review_status"] == "unreviewed"
                           and str(a["ingestion_run_id"]) == run.run_id for a in aliases)


def token(services, tenant, user="alice", role=None, **meta):
    claims = {"sub": user, "aud": "authenticated", "exp": int(time.time()) + 600,
              "app_metadata": {"tenant_id": tenant, "role": role, **meta}}
    return {"Authorization": f"Bearer {jwt.encode(claims, services.settings.supabase_jwt_secret, algorithm='HS256')}"}


def test_api(services, tenant):
    with TestClient(create_app(services)) as client:
        assert client.get("/health").json() == {"status": "ok"}
        files = {"file": ("m.pdf", manual(), "application/pdf")}
        assert client.post("/documents", files=files, data={"title": "M"}).status_code == 401
        public = client.post("/documents", files=files, data={"title": "M", "visibility": "public"},
                             headers=token(services, tenant))
        assert public.status_code == 403
        bad = client.post("/documents", files={"file": ("x.pdf", b"hello", "application/pdf")},
                          data={"title": "M"}, headers=token(services, tenant))
        assert (bad.status_code, bad.json()["error"]["code"]) == (422, "invalid_input")
        first = client.post("/documents", files=files, data={"title": "M"}, headers=token(services, tenant))
        assert first.status_code == 201, first.text
        again = client.post("/documents", files=files, data={"title": "M"}, headers=token(services, tenant))
        assert again.status_code == 200 and again.json()["duplicate"]
        document_id, run_id = first.json()["document_id"], first.json()["run_id"]
        assert client.get(f"/runs/{run_id}", headers=token(services, "elsewhere")).status_code == 404
        assert client.get(f"/runs/{run_id}", headers=token(services, "public")).status_code == 401
        assert client.post(f"/documents/{document_id}/ingest",
                           headers=token(services, "elsewhere")).status_code == 404
        assert client.post(f"/documents/{document_id}/ingest", headers=token(services, tenant)).status_code == 202
        status = client.get(f"/runs/{run_id}", headers=token(services, tenant)).json()
        assert status["status"] == "complete", status
        assert client.get("/runs/not-a-uuid", headers=token(services, tenant)).status_code == 422


def test_a_concept_over_three_pages_is_one_saved_node(services, tenant):
    doc, _ = ingest(services, tenant)
    nodes, _ = read(services, PUBLIC_TENANT, doc["document_id"])
    concept = next(n for n in nodes if "Superelevation transitions should" in n["clean_text"])
    assert (concept["kind"], concept["pdf_page"], concept["page_end"]) == ("concept", 1, 3)
    assert "This page has text and carries no revision date." in concept["clean_text"]
    # The heading is the concept's title, so it is not judged as a rule.
    assert concept["clean_text"][:concept["heading_end"]].strip() == "203.4 Superelevation"


def test_an_unusable_plan_stops_the_stage_and_saves_nothing(services, tenant):
    services.llm = FakeLLM(lambda step, payload: "unparsable" if step == "plan_concepts" else None)
    principal = Principal(tenant, "alice")
    doc = register_document(services, principal, manual(), title="M", file_name="m.pdf", visibility="public")
    with pytest.raises(RuntimeError, match="no valid concept plan"):
        run_ingestion(services, Scope.for_user(principal), doc["run_id"])
    assert read(services, PUBLIC_TENANT, doc["document_id"]) == ([], [])


def plan_calls(services):
    return [p["page_id"] for step, p in services.llm.calls if step == "plan_concepts"]


def test_pages_planned_before_a_failure_are_not_asked_again(services, tenant):
    broken = {"on": True}

    def fail_last_page(step, payload):
        if step == "plan_concepts" and payload["page_id"] == "p3" and broken["on"]:
            return "unparsable"

    services.llm = FakeLLM(fail_last_page)
    principal = Principal(tenant, "alice")
    doc = register_document(services, principal, manual(), title="M", file_name="m.pdf", visibility="public")
    scope = Scope.for_user(principal)
    with pytest.raises(RuntimeError, match="p3"):
        run_ingestion(services, scope, doc["run_id"])
    assert {"p1", "p2"} <= set(plan_calls(services))
    with sql_connection(services) as conn:
        saved = conn.execute("SELECT page_id FROM concept_plans ORDER BY page_id").fetchall()
    assert [r["page_id"] for r in saved] == ["p1", "p2"]        # kept although the stage rolled back

    broken["on"] = False
    services.llm.calls.clear()
    assert run_ingestion(services, scope, doc["run_id"]).status == "complete"
    assert set(plan_calls(services)) == {"p3"}                  # only the page that had failed


def test_a_later_failure_in_the_stage_does_not_ask_for_the_plan_again(services, tenant):
    services.bm25.fail = True
    principal = Principal(tenant, "alice")
    doc = register_document(services, principal, manual(), title="M", file_name="m.pdf", visibility="public")
    scope = Scope.for_user(principal)
    with pytest.raises(ConnectionError):
        run_ingestion(services, scope, doc["run_id"])
    assert len(plan_calls(services)) == 3
    services.bm25.fail = False
    services.llm.calls.clear()
    assert run_ingestion(services, scope, doc["run_id"]).status == "complete"
    assert plan_calls(services) == []


def test_the_saved_plan_is_only_reused_for_the_same_question(services, monkeypatch):
    from dataclasses import replace
    from types import SimpleNamespace

    from uepp.ingestion.chains import plan_concepts
    from uepp.ingestion.stages.stage2_segment import question_hash

    models = services.config.models
    ctx = SimpleNamespace(config=SimpleNamespace(models=models))
    base = question_hash(ctx, {"page_id": "p1", "lines": "[0] a"})
    assert question_hash(ctx, {"page_id": "p1", "lines": "[0] b"}) != base            # another page text
    other_model = {**models, "tiers": {**models["tiers"], "mid": {**models["tiers"]["mid"], "model": "another"}}}
    assert question_hash(SimpleNamespace(config=SimpleNamespace(models=other_model)),
                         {"page_id": "p1", "lines": "[0] a"}) != base                  # another model
    monkeypatch.setattr(plan_concepts, "STEP", replace(plan_concepts.STEP, system=plan_concepts.STEP.system + " "))
    assert question_hash(ctx, {"page_id": "p1", "lines": "[0] a"}) != base            # other instructions


def test_table_notes_are_saved_in_the_table_node_and_linked_to_their_rows(services, tenant):
    from tests.fixtures.fakes import plan_page_with_notes

    services.llm = FakeLLM(lambda step, payload: plan_page_with_notes(payload) if step == "plan_concepts" else None)
    doc, run = ingest(services, tenant)
    assert run.status == "complete"
    nodes, _ = read(services, PUBLIC_TENANT, doc["document_id"])
    assert not [n for n in nodes if n["kind"] == "footnote"]
    table = next(n for n in nodes if "Local Facilities (1)" in n["clean_text"])
    assert table["kind"] == "table" and table["table_label"] == "9.1A" and table["header_context"][0] == "Table 9.1A"
    [note] = table["table_json"]["footnotes"]
    assert note["rows"] == [0] and table["clean_text"][note["start"] : note["end"]] == note["text"]
    assert note["text"] == "(1) Applies to new construction only."
    assert not any("Applies to new construction" in n["clean_text"] for n in nodes if n["kind"] == "concept")


def bad_request() -> Exception:
    import httpx
    import openai

    request = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    return openai.BadRequestError("something went wrong reading your request",
                                  response=httpx.Response(400, request=request), body=None)


def test_a_request_the_provider_rejects_is_a_gap_and_the_run_goes_on(services, tenant):
    asked = []

    def reject_first_node(step, payload):
        if step == "extract_terms_from_node":
            asked.append(payload["node_id"])
            if payload["node_id"] == asked[0]:
                raise bad_request()

    services.llm = FakeLLM(reject_first_node)
    doc, run = ingest(services, tenant)
    assert (run.status, run.stage_done) == ("complete", "6")
    assert asked.count(asked[0]) == 2   # asked once more before giving up
    with services.db.session() as session:
        gaps = select_run_gaps(session, PUBLIC_TENANT, run.run_id)
    [gap] = [g for g in gaps if g["step"] == "extract_terms_from_node" and g["kind"] == "invalid_ai_output"]
    assert gap["subject_id"] == asked[0] and "rejected the request" in gap["detail"]


def test_a_rejected_request_that_works_on_the_second_try_leaves_no_gap(services, tenant):
    tries = []

    def reject_once(step, payload):
        if step == "extract_terms_from_node" and not tries:
            tries.append(payload["node_id"])
            raise bad_request()

    services.llm = FakeLLM(reject_once)
    doc, run = ingest(services, tenant)
    assert run.status == "complete"
    with services.db.session() as session:
        gaps = select_run_gaps(session, PUBLIC_TENANT, run.run_id)
    assert not [g for g in gaps if g["step"] == "extract_terms_from_node" and g["kind"] == "invalid_ai_output"]


def test_many_rejected_requests_stop_the_stage(services, tenant):
    def reject_all(step, payload):
        if step == "extract_terms_from_node":
            raise bad_request()

    services.llm = FakeLLM(reject_all)
    principal = Principal(tenant, "alice")
    doc = register_document(services, principal, manual(), title="M", file_name="m.pdf", visibility="public")
    scope = Scope.for_user(principal)
    with pytest.raises(RuntimeError, match="rejected 6 of 6"):
        run_ingestion(services, scope, doc["run_id"])
    with services.db.session() as session:
        run = select_run(session, scope, doc["run_id"])
    assert (run.status, run.failed_stage) == ("failed", "3a")
    # Once the cause is fixed, the run resumes and finishes.
    services.llm = FakeLLM()
    assert run_ingestion(services, scope, doc["run_id"]).status == "complete"
