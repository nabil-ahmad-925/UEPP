"""The ingestion_runs table. These functions return IngestionRun objects."""
from datetime import timedelta

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from uepp.core.tenant import Scope
from uepp.repositories.models import IngestionRun
from uepp.schemas.database import PublicIngestionRunsInsert
from uepp.schemas.enums import RunStatus


def save_new_run(session: Session, run: PublicIngestionRunsInsert) -> None:
    """Insert a run. If the same upload already created it, leave it as it is."""
    statement = insert(IngestionRun).values(**run).on_conflict_do_nothing(index_elements=[IngestionRun.run_id])
    session.execute(statement)


def select_run(session: Session, scope: Scope, run_id: str) -> IngestionRun | None:
    query = select(IngestionRun).where(
        IngestionRun.tenant_id.in_(scope.tenants),
        IngestionRun.run_id == run_id,
    )
    return session.scalar(query, execution_options={"populate_existing": True})


def select_latest_run(session: Session, scope: Scope, document_id: str) -> IngestionRun | None:
    query = (
        select(IngestionRun)
        .where(IngestionRun.tenant_id.in_(scope.tenants), IngestionRun.document_id == document_id)
        .order_by(IngestionRun.created_at.desc())
        .limit(1)
    )
    return session.scalar(query, execution_options={"populate_existing": True})


def select_latest_runs(session: Session, scope: Scope) -> list[IngestionRun]:
    """The newest run of every visible document, newest upload first."""
    query = (
        select(IngestionRun)
        .ext(distinct_on(IngestionRun.document_id))
        .where(IngestionRun.tenant_id.in_(scope.tenants))
        .order_by(IngestionRun.document_id, IngestionRun.created_at.desc())
    )
    runs = list(session.scalars(query, execution_options={"populate_existing": True}))
    return sorted(runs, key=lambda run: run.created_at, reverse=True)


def update_run_claim(session: Session, tenant: str, run_id: str, token: str, stale_minutes: int,
                     force: bool) -> IngestionRun | None:
    """Atomically take a run that is not complete and not actively running elsewhere."""
    conditions = [
        IngestionRun.tenant_id == tenant,
        IngestionRun.run_id == run_id,
        IngestionRun.status != RunStatus.COMPLETE,
    ]
    if not force:
        conditions.append(or_(
            IngestionRun.status != RunStatus.RUNNING,
            IngestionRun.updated_at < func.now() - timedelta(minutes=stale_minutes),
        ))
    statement = (
        update(IngestionRun)
        .where(*conditions)
        .values(
            status=RunStatus.RUNNING, claim_token=token, error=None, failed_stage=None, updated_at=func.now(),
            started_at=func.coalesce(IngestionRun.started_at, func.now()),
        )
        .returning(IngestionRun)
    )
    return session.scalar(statement, execution_options={"populate_existing": True})


def update_stage_done(session: Session, tenant: str, run_id: str, token: str, stage: str, status: str) -> bool:
    result = session.execute(
        update(IngestionRun)
        .where(*_owned_by(tenant, run_id, token))
        .values(stage_done=stage, status=status, updated_at=func.now(),
                finished_at=func.now() if status == RunStatus.COMPLETE else None)
    )
    return result.rowcount == 1


def update_run_failed(session: Session, tenant: str, run_id: str, token: str, stage: str, error: str) -> None:
    session.execute(
        update(IngestionRun)
        .where(*_owned_by(tenant, run_id, token))
        .values(status=RunStatus.FAILED, failed_stage=stage, error=error[:2000], updated_at=func.now())
    )


def update_run_released(session: Session, tenant: str, run_id: str, token: str) -> None:
    """Stop deliberately between stages, leaving the run resumable."""
    session.execute(
        update(IngestionRun)
        .where(*_owned_by(tenant, run_id, token), IngestionRun.status == RunStatus.RUNNING)
        .values(status=RunStatus.REGISTERED, claim_token=None, updated_at=func.now())
    )


def update_run_reopened(session: Session, tenant: str, run_id: str, stage_done: str,
                        full_sections: list[str]) -> None:
    session.execute(
        update(IngestionRun)
        .where(IngestionRun.tenant_id == tenant, IngestionRun.run_id == run_id,
               IngestionRun.status == RunStatus.COMPLETE)
        .values(status=RunStatus.REGISTERED, stage_done=stage_done, claim_token=None,
                full_sections=full_sections, finished_at=None, updated_at=func.now())
    )


def _owned_by(tenant: str, run_id: str, token: str) -> tuple:
    """Only the worker holding the claim token may change the run."""
    return (IngestionRun.tenant_id == tenant, IngestionRun.run_id == run_id, IngestionRun.claim_token == token)
