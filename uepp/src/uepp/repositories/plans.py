"""table: concept_plans, the planning model's answer for each page of a document."""
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from uepp.repositories.base import fetch_all, upsert_rows
from uepp.repositories.models import ConceptPlan


def save_plans(session: Session, tenant: str, rows: Iterable[dict]) -> None:
    upsert_rows(session, ConceptPlan, tenant, rows)


def select_plans(session: Session, tenant: str, document_id: str) -> dict[str, dict]:
    """page_id -> {question_hash, answer} for every page already planned."""
    rows = fetch_all(session, select(ConceptPlan.page_id, ConceptPlan.question_hash, ConceptPlan.answer).where(
        ConceptPlan.tenant_id == tenant, ConceptPlan.document_id == document_id))
    return {r["page_id"]: r for r in rows}
