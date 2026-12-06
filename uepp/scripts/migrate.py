"""Apply the SQL migrations to Supabase Postgres and to ParadeDB. Safe to re-run."""
import argparse
from pathlib import Path

import psycopg

from uepp.config.settings import get_settings

ROOT = Path(__file__).resolve().parents[1] / "migrations"


def apply(url: str, files: list[Path]) -> None:
    with psycopg.connect(url) as conn:  # one transaction per database
        for path in files:
            conn.execute(path.read_text())
            print(f"applied {path.relative_to(ROOT)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=["all", "postgres", "paradedb"], default="all")
    target = parser.parse_args().target
    settings = get_settings()
    if target in ("all", "postgres"):
        apply(settings.database_url, sorted(ROOT.glob("*.sql")))
    if target in ("all", "paradedb"):
        apply(settings.paradedb_url, sorted((ROOT / "paradedb").glob("*.sql")))
