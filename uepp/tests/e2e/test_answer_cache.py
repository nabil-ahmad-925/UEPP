"""Saved AI answers: the same question is not paid for twice."""
import pytest

from tests.e2e.test_ingestion import ingest, read
from tests.fixtures.fakes import FakeLLM
from tests.sql import sql_connection
from uepp.core.tenant import PUBLIC_TENANT, Principal, Scope
from uepp.ingestion import answer_cache
from uepp.ingestion.chains import check_rule_wording
from uepp.ingestion.runner import run_ingestion
from uepp.services.deletion_service import delete_document
from uepp.services.document_service import register_document
from tests.fixtures.pdfs import manual


def cached_rows(services, document_id=None):
    with sql_connection(services) as conn:
        if document_id:
            return conn.execute("SELECT count(*) AS n FROM ai_answer_cache WHERE document_id = %s",
                                (document_id,)).fetchone()["n"]
        return conn.execute("SELECT count(*) AS n FROM ai_answer_cache").fetchone()["n"]


def outcome(services, doc_id):
    nodes, clauses = read(services, PUBLIC_TENANT, doc_id)
    return ([(n["node_id"], n["clean_text"], n["role"]) for n in nodes],
            sorted((c["node_id"], c["ordinal"], c["requirement_class"]) for c in clauses))


def test_ingesting_the_same_file_again_after_emptying_the_data_asks_the_ai_nothing(services, tenant):
    doc, run = ingest(services, tenant)
    assert run.status == "complete" and services.llm.calls
    first = outcome(services, doc["document_id"])
    assert cached_rows(services) > 0

    # "empty all" keeping the saved answers: every table but the cache
    with sql_connection(services) as conn:
        conn.execute("TRUNCATE documents, concepts CASCADE")
    services.llm = FakeLLM()
    doc, run = ingest(services, tenant)
    assert run.status == "complete"
    assert services.llm.calls == []                       # every answer was reused
    assert outcome(services, doc["document_id"]) == first  # and gave the same result


def test_a_stage_that_stops_halfway_keeps_the_answers_it_already_had(services, tenant):
    def stop_at_names(step, payload):
        if step.startswith("propose_canonical_names"):
            raise TimeoutError("server stopped")

    services.llm = FakeLLM(stop_at_names)
    principal = Principal(tenant, "alice")
    doc = register_document(services, principal, manual(), title="M", file_name="m.pdf", visibility="public")
    scope = Scope.for_user(principal)
    with pytest.raises(TimeoutError):
        run_ingestion(services, scope, doc["run_id"])
    asked_before = sum(1 for step, _ in services.llm.calls if step == "extract_terms_from_node")
    assert asked_before

    services.llm = FakeLLM()
    assert run_ingestion(services, scope, doc["run_id"]).status == "complete"
    assert not [s for s, _ in services.llm.calls if s == "extract_terms_from_node"]   # reused, not asked again


def test_deleting_a_file_deletes_its_saved_answers(services, tenant):
    doc, _ = ingest(services, tenant)
    assert cached_rows(services, doc["document_id"]) > 0
    admin = Principal(tenant, "admin", role=services.settings.public_uploader_role)
    delete_document(services, admin, Scope.for_user(admin), doc["document_id"])
    assert cached_rows(services, doc["document_id"]) == 0


def test_with_the_cache_off_every_question_is_asked(services, tenant):
    ingest(services, tenant)
    with sql_connection(services) as conn:
        conn.execute("TRUNCATE documents, concepts CASCADE")
    services.config.models["answer_cache"] = False
    services.llm = FakeLLM()
    _, run = ingest(services, tenant)
    assert run.status == "complete" and services.llm.calls


def test_a_changed_prompt_model_or_tenant_asks_again():
    payload = {"item_id": "n#1", "sentence": "The engineer must sign."}
    models = ["gpt-6-luna", "gpt-6.1-terra"]
    step = check_rule_wording.STEP
    key = answer_cache.answer_key("trial", step, models, payload)
    assert key == answer_cache.answer_key("trial", step, models, dict(payload))
    changed_prompt = step.__class__(step.name, step.schema, step.system + " Be brief.", step.validate)
    assert answer_cache.answer_key("trial", changed_prompt, models, payload) != key
    assert answer_cache.answer_key("trial", step, ["gpt-6.1-terra"], payload) != key
    assert answer_cache.answer_key("client-b", step, models, payload) != key
    assert answer_cache.answer_key("trial", step, models, {**payload, "sentence": "x"}) != key
