"""Integration tests run against a throwaway Postgres with pgvector (pixeltable-pgserver)."""
import json
import shutil
import tempfile
import uuid
from pathlib import Path

import pytest

from tests.fixtures.fakes import FakeLLM, MemoryBM25
from uepp.repositories.regressions import save_regressions
from uepp.config.settings import AppConfig, Settings
from uepp.core.db import Database
from uepp.core.storage import LocalStorage
from uepp.ingestion.context import Services
from uepp.llm.embeddings import HashEmbedder

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "tests" / "test_log.jsonl"


@pytest.fixture(scope="session")
def database_url():
    pgserver = pytest.importorskip("pixeltable_pgserver")
    directory = tempfile.mkdtemp(prefix="uepp-pg-")
    server = pgserver.get_server(directory, cleanup_mode="stop")
    url = server.get_uri()
    import psycopg

    with psycopg.connect(url) as conn:
        for path in sorted((ROOT / "migrations").glob("*.sql")):
            conn.execute(path.read_text())
        for path in sorted((ROOT / "migrations").glob("*.sql")):
            conn.execute(path.read_text())  # migrations must be re-runnable
    yield url
    server.cleanup()
    shutil.rmtree(directory, ignore_errors=True)


@pytest.fixture
def services(database_url, tmp_path):
    # Public rows are shared by every tenant, so each test starts from an empty store.
    import psycopg

    with psycopg.connect(database_url) as conn:
        conn.execute("TRUNCATE documents, concepts, ai_answer_cache CASCADE")
    settings = Settings(_env_file=None, database_url=database_url, storage_dir=tmp_path,
                        supabase_jwt_secret="test-secret-that-is-long-enough-32b", supabase_jwks_url=None)
    app = Services(settings=settings, config=AppConfig(), db=Database(database_url, 4),
                   storage=LocalStorage(tmp_path), llm=FakeLLM(), embedder=HashEmbedder(), bm25=MemoryBM25())
    yield app
    app.db.close()


@pytest.fixture
def tenant() -> str:
    return f"tenant-{uuid.uuid4().hex[:8]}"


@pytest.fixture(scope="session")
def test_log(database_url):
    """Done-criteria log (input, expected, actual, pass or fail, evidence), kept in regression_runs too."""
    LOG.write_text("")
    db = Database(database_url, 1)

    def record(case: str, input_, expected, actual, evidence=None) -> None:
        passed = expected == actual
        with db.session() as session:
            save_regressions(session, "public", [{
                "regression_run_id": str(uuid.uuid4()), "source_owner": "test-runner", "test_id": case,
                "input": {"value": input_}, "expected": {"value": expected}, "actual": {"value": actual},
                "passed": passed, "evidence": {"value": evidence},
            }])
        with LOG.open("a") as handle:
            handle.write(json.dumps({"case": case, "input": input_, "expected": expected, "actual": actual,
                                     "result": "pass" if passed else "fail", "evidence": evidence}) + "\n")
        assert passed, f"{case}: expected {expected!r}, got {actual!r}"

    yield record
    db.close()
