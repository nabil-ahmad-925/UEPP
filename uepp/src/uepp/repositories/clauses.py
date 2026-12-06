"""Requirement clauses and authority models."""
from typing import Iterable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from uepp.core.tenant import Scope
from uepp.repositories.base import fetch_all, fetch_one, upsert_rows
from uepp.repositories.models import AuthorityModel, RequirementClause


# --- table: requirement_clauses ---

def save_clauses(session: Session, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    upsert_rows(session, RequirementClause, tenant, rows, update=update)


def select_document_clauses(session: Session, tenant: str, document_id: str) -> list[dict]:
    return fetch_all(session, (
        select(RequirementClause.__table__)
        .where(RequirementClause.tenant_id == tenant, RequirementClause.document_id == document_id)
        .order_by(RequirementClause.node_id, RequirementClause.ordinal)
    ))


def select_classes_by_node(session: Session, scope: Scope) -> dict[str, list[str]]:
    """node_id -> the requirement classes of its resolved clauses."""
    rows = fetch_all(session, (
        select(RequirementClause.node_id,
               func.array_agg(RequirementClause.requirement_class.distinct()).label("classes"))
        .where(RequirementClause.tenant_id.in_(scope.tenants), RequirementClause.class_status != "UNRESOLVED")
        .group_by(RequirementClause.node_id)
    ))
    return {r["node_id"]: r["classes"] for r in rows}


# --- table: authority_models ---

def save_authority_models(session: Session, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    upsert_rows(session, AuthorityModel, tenant, rows, update=update)


def select_authority_model(session: Session, tenant: str, document_id: str) -> dict | None:
    return fetch_one(session, select(AuthorityModel.__table__).where(
        AuthorityModel.tenant_id == tenant,
        AuthorityModel.document_id == document_id,
    ))
