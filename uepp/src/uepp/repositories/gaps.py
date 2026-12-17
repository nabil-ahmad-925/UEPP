from typing import Iterable

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from uepp.repositories.base import fetch_all, upsert_rows
from uepp.repositories.models import ProcessingGap


def save_gaps(session: Session, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    upsert_rows(session, ProcessingGap, tenant, rows, update=update)


def select_run_gaps(session: Session, tenant: str, run_id: str) -> list[dict]:
    return fetch_all(session, (
        select(ProcessingGap.__table__)
        .where(ProcessingGap.tenant_id == tenant, ProcessingGap.ingestion_run_id == run_id)
        .order_by(ProcessingGap.stage, ProcessingGap.step, ProcessingGap.kind, ProcessingGap.subject_id)
    ))


def select_gap_counts(session: Session, tenant: str, run_id: str) -> dict[str, int]:
    rows = fetch_all(session, (
        select(ProcessingGap.kind, func.count().label("n"))
        .where(ProcessingGap.tenant_id == tenant, ProcessingGap.ingestion_run_id == run_id)
        .group_by(ProcessingGap.kind)
    ))
    return {r["kind"]: r["n"] for r in rows}


def delete_gaps(session: Session, tenant: str, kind: str, subject_ids: list[str]) -> None:
    """Remove gaps of one kind for these subjects, in this tenant only. Used when a later run resolves them."""
    for i in range(0, len(subject_ids), 1000):
        session.execute(delete(ProcessingGap).where(
            ProcessingGap.tenant_id == tenant, ProcessingGap.kind == kind,
            ProcessingGap.subject_id.in_(subject_ids[i : i + 1000])))
