"""table: ai_answer_cache, valid AI answers kept for the same question asked again."""
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from uepp.repositories.base import fetch_all
from uepp.repositories.models import AIAnswer

_CHUNK = 1000


def select_answers(session: Session, tenant: str, keys: list[str]) -> dict[str, dict]:
    """cache_key -> answer, for the keys that have one."""
    found: dict[str, dict] = {}
    for start in range(0, len(keys), _CHUNK):
        rows = fetch_all(session, select(AIAnswer.cache_key, AIAnswer.answer).where(
            AIAnswer.tenant_id == tenant, AIAnswer.cache_key.in_(keys[start:start + _CHUNK])))
        found.update({r["cache_key"]: r["answer"] for r in rows})
    return found


def save_answers(session: Session, rows: list[dict]) -> None:
    """Keep the answers. A key already saved keeps its first answer."""
    for start in range(0, len(rows), _CHUNK):
        session.execute(insert(AIAnswer).values(rows[start:start + _CHUNK]).on_conflict_do_nothing())
