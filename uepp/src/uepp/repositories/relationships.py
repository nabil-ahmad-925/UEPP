"""Relationships, applicability rules and dependency chains."""
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from uepp.core.tenant import Scope
from uepp.repositories.base import fetch_all, upsert_rows
from uepp.repositories.models import ApplicabilityRule, DependencyChain, Relationship


# --- table: relationships ---

def save_relationships(session: Session, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    upsert_rows(session, Relationship, tenant, rows, update=update)


def select_relationship_ids(session: Session, tenant: str, document_id: str) -> set[str]:
    query = select(Relationship.relationship_id).where(
        Relationship.tenant_id == tenant,
        Relationship.document_id == document_id,
    )
    return set(session.scalars(query))


def select_visible_relationships(session: Session, scope: Scope, *, evidence_status: str | None = None,
                                 governing_only: bool = False) -> list[dict]:
    query = select(Relationship.__table__).where(Relationship.tenant_id.in_(scope.tenants))
    if evidence_status is not None:
        query = query.where(Relationship.evidence_status == evidence_status)
    if governing_only:
        query = query.where(Relationship.usable_for_governing)
    return fetch_all(session, query.order_by(Relationship.relationship_id))


# --- table: applicability_rules ---

def save_rules(session: Session, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    upsert_rows(session, ApplicabilityRule, tenant, rows, update=update)


def select_ruled_node_ids(session: Session, tenant: str, run_id: str) -> set[str]:
    query = select(ApplicabilityRule.node_id).where(
        ApplicabilityRule.tenant_id == tenant,
        ApplicabilityRule.ingestion_run_id == run_id,
    )
    return set(session.scalars(query))


# --- table: dependency_chains ---

def save_chains(session: Session, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    upsert_rows(session, DependencyChain, tenant, rows, update=update)
