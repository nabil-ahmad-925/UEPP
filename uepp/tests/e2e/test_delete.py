"""Deleting a file removes its nodes and everything built from them, and nothing else."""
import pytest
from fastapi.testclient import TestClient

from tests.e2e.test_ingestion import ingest, no_rules, private_manual, snapshot, token
from tests.fixtures.fakes import FakeLLM
from tests.sql import sql_connection
from uepp.core.tenant import PUBLIC_TENANT
from uepp.main_ingestion import create_app

SHARED = ("concepts", "concept_aliases", "concept_evidence", "relationships")


def rows_of(services, document_id):
    """Rows that still belong to a document, by table. Empty when it is fully gone."""
    found = {}
    with sql_connection(services) as conn:
        tables = [r["table_name"] for r in conn.execute(
            "SELECT DISTINCT table_name FROM information_schema.columns WHERE table_schema = 'public' "
            "AND column_name = 'document_id'").fetchall()]
        for table in tables:
            n = conn.execute(f"SELECT count(*) AS n FROM {table} WHERE document_id = %s", (document_id,)).fetchone()["n"]
            if n:
                found[table] = n
        n = conn.execute("SELECT count(*) AS n FROM relationships WHERE source_document_id = %s "
                         "OR target_document_id = %s", (document_id, document_id)).fetchone()["n"]
        if n:
            found["relationships (ends)"] = n
    return found


def two_documents(services):
    public, _ = ingest(services, "client-a")
    services.llm = FakeLLM(no_rules)
    private, _ = ingest(services, "client-b", private_manual(), user="bob", visibility="private", title="Note")
    return public, private


def test_deleting_a_private_file_removes_all_of_it_and_nothing_public(services):
    public, private = two_documents(services)
    assert rows_of(services, private["document_id"]) and services.bm25.count("client-b", private["document_id"])
    before = {t: snapshot(services, t, PUBLIC_TENANT) for t in SHARED}
    own = lambda rows: {t: n for t, n in rows.items() if t != "relationships (ends)"}   # links made by the client's file go with it
    public_rows = own(rows_of(services, public["document_id"]))
    stored = services.settings.storage_dir

    with TestClient(create_app(services)) as client:
        headers = token(services, "client-b", user="bob")
        done = client.delete(f"/documents/{private['document_id']}", headers=headers)
        assert done.status_code == 200, done.text
        body = done.json()
        assert body["warnings"] == [] and body["deleted"]["source_nodes"] > 0 and body["deleted"]["documents"] == 1

        assert rows_of(services, private["document_id"]) == {}
        assert services.bm25.count("client-b", private["document_id"]) == 0
        assert not any(stored.rglob(f"{private['document_id']}.pdf"))
        assert {t: snapshot(services, t, PUBLIC_TENANT) for t in SHARED} == before
        assert own(rows_of(services, public["document_id"])) == public_rows
        assert services.bm25.count(PUBLIC_TENANT, public["document_id"]) > 0
        assert client.get("/documents", headers=headers).json() != []          # the public file is still listed
        assert client.delete(f"/documents/{private['document_id']}", headers=headers).status_code == 404


def test_deleting_a_public_file_also_removes_links_other_clients_made_to_it(services):
    public, private = two_documents(services)
    own_rows = rows_of(services, private["document_id"])
    assert any(t == "relationships" for t in own_rows)

    with TestClient(create_app(services)) as client:
        client_headers = token(services, "client-b", user="bob")
        # a client may not delete a shared file; the uploader role may
        assert client.delete(f"/documents/{public['document_id']}", headers=client_headers).status_code == 403
        admin = token(services, "client-a", role=services.settings.public_uploader_role)
        done = client.delete(f"/documents/{public['document_id']}", headers=admin)
        assert done.status_code == 200, done.text

    assert rows_of(services, public["document_id"]) == {}
    assert services.bm25.count(PUBLIC_TENANT, public["document_id"]) == 0
    left = rows_of(services, private["document_id"])
    assert left["source_nodes"] == own_rows["source_nodes"]                      # the client's file is intact
    with sql_connection(services) as conn:
        assert conn.execute("SELECT count(*) AS n FROM concepts WHERE public_concept_id IS NOT NULL").fetchone()["n"] == 0


def test_another_client_cannot_delete_a_file_and_a_running_file_is_refused(services):
    _, private = two_documents(services)
    url = f"/documents/{private['document_id']}"
    with TestClient(create_app(services)) as client:
        assert client.delete(url, headers=token(services, "client-a")).status_code == 404   # cannot even see it
        owner = token(services, "client-b", user="bob")
        with sql_connection(services) as conn:
            conn.execute("UPDATE ingestion_runs SET status = 'running', updated_at = now() WHERE document_id = %s",
                         (private["document_id"],))
        busy = client.delete(url, headers=owner)
        assert (busy.status_code, busy.json()["error"]["code"]) == (409, "conflict")
        assert rows_of(services, private["document_id"])                                   # nothing was removed
        with sql_connection(services) as conn:
            conn.execute("UPDATE ingestion_runs SET updated_at = now() - interval '1 day' WHERE document_id = %s",
                         (private["document_id"],))
        assert client.delete(url, headers=owner).status_code == 200                        # a stale run may go


def test_a_failed_search_copy_clean_up_is_reported_not_hidden(services):
    _, private = two_documents(services)

    def broken(*args):
        raise ConnectionError("search database unreachable")

    services.bm25.prune = broken
    with TestClient(create_app(services)) as client:
        done = client.delete(f"/documents/{private['document_id']}", headers=token(services, "client-b", user="bob"))
    assert done.status_code == 200 and done.json()["warnings"] == ["The search copy could not be removed"]
    assert rows_of(services, private["document_id"]) == {}                                 # the database part still went


def test_the_same_file_can_be_uploaded_again_after_it_was_deleted(services):
    _, private = two_documents(services)
    with TestClient(create_app(services)) as client:
        assert client.delete(f"/documents/{private['document_id']}",
                             headers=token(services, "client-b", user="bob")).status_code == 200
    again, run = ingest(services, "client-b", private_manual(), user="bob", visibility="private", title="Note")
    assert again["document_id"] == private["document_id"] and run.status == "complete"
    assert rows_of(services, again["document_id"])
