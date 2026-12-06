from typing import Iterable

from sqlalchemy import bindparam, select, update
from sqlalchemy.orm import Session

from uepp.repositories.base import fetch_all, upsert_rows
from uepp.repositories.models import CandidatePair


def save_pairs(session: Session, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    upsert_rows(session, CandidatePair, tenant, rows, update=update)


def select_pending_pairs(session: Session, tenant: str, document_id: str) -> list[dict]:
    return fetch_all(session, (
        select(CandidatePair.__table__)
        .where(CandidatePair.tenant_id == tenant, CandidatePair.document_id == document_id,
               CandidatePair.status == "candidate")
        .order_by(CandidatePair.score.desc(), CandidatePair.pair_id)
    ))


def select_referencing_pairs(session: Session, tenant: str, document_id: str) -> list[dict]:
    """Every pair carrying a written pointer, whether or not it fitted the budget."""
    return fetch_all(session, (
        select(CandidatePair.__table__)
        .where(CandidatePair.tenant_id == tenant, CandidatePair.document_id == document_id,
               CandidatePair.signals.has_key("explicit_reference"))
        .order_by(CandidatePair.pair_id)
    ))


def update_pair_status(session: Session, tenant: str, updates: list[tuple[str, str, str | None]]) -> None:
    """`updates` is a list of (pair_id, status, drop_reason)."""
    if not updates:
        return
    table = CandidatePair.__table__
    statement = (
        update(table)
        .where(table.c.tenant_id == tenant, table.c.pair_id == bindparam("id"))
        .values(status=bindparam("new_status"), drop_reason=bindparam("reason"))
    )
    session.execute(statement, [{"id": i, "new_status": s, "reason": r} for i, s, r in updates])
