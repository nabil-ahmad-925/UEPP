"""A reviewer's decision about a clause, kept in review_events. The clause row stays as the AI proposed it."""
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from uepp.repositories.base import fetch_one
from uepp.repositories.concepts import save_reviews
from uepp.repositories.models import RequirementClause, ReviewEvent

KIND = "clause_class"


def select_own_clause(session: Session, tenant: str, document_id: str, clause_id: str) -> dict | None:
    """The clause, only when it belongs to this tenant: nobody decides about another tenant's rows."""
    return fetch_one(session, select(RequirementClause.__table__).where(
        RequirementClause.tenant_id == tenant, RequirementClause.document_id == document_id,
        RequirementClause.clause_id == clause_id))


def select_decision(session: Session, tenant: str, document_id: str, clause_id: str) -> dict | None:
    return fetch_one(session, select(ReviewEvent.__table__).where(
        ReviewEvent.tenant_id == tenant, ReviewEvent.document_id == document_id,
        ReviewEvent.kind == KIND, ReviewEvent.subject_id == clause_id))


def save_decision(session: Session, tenant: str, row: dict) -> None:
    save_reviews(session, tenant, [row], update=True)


def delete_decision(session: Session, tenant: str, document_id: str, clause_id: str) -> None:
    session.execute(delete(ReviewEvent).where(
        ReviewEvent.tenant_id == tenant, ReviewEvent.document_id == document_id,
        ReviewEvent.kind == KIND, ReviewEvent.subject_id == clause_id))
