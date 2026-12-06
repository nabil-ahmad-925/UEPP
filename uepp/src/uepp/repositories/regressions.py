from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from uepp.repositories.base import fetch_all, upsert_rows
from uepp.repositories.models import RegressionRun


def save_regressions(session: Session, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    upsert_rows(session, RegressionRun, tenant, rows, update=update)


def select_regressions(session: Session, tenant: str, test_id: str) -> list[dict]:
    return fetch_all(session, (
        select(RegressionRun.__table__)
        .where(RegressionRun.tenant_id == tenant, RegressionRun.test_id == test_id)
        .order_by(RegressionRun.run_at)
    ))
