"""Concepts, their aliases and evidence, node links and review events."""
from typing import Iterable

from sqlalchemy import Text, func, literal_column, select
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Session

from uepp.core.tenant import Scope
from uepp.repositories.base import fetch_all, upsert_rows
from uepp.repositories.models import Concept, ConceptAlias, ConceptEvidence, NodeConcept, ReviewEvent


# --- table: concepts ---

def save_concepts(session: Session, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    upsert_rows(session, Concept, tenant, rows, update=update)


def select_concept_registry(session: Session, scope: Scope) -> list[dict]:
    """Concepts inside the access boundary, each with its aliases and one evidence set."""
    aliases = (
        select(func.array_agg(ConceptAlias.alias.distinct(), type_=ARRAY(Text)))
        .where(ConceptAlias.tenant_id == Concept.tenant_id, ConceptAlias.concept_id == Concept.concept_id,
               ConceptAlias.tenant_id.in_(scope.tenants))
        .scalar_subquery()
    )
    one_quote = func.jsonb_build_object(
        literal_column("'node_id'"), ConceptEvidence.node_id, literal_column("'text'"), ConceptEvidence.quote)
    evidence = (
        select(func.jsonb_agg(one_quote, type_=JSONB))
        .where(ConceptEvidence.tenant_id == Concept.tenant_id, ConceptEvidence.concept_id == Concept.concept_id,
               ConceptEvidence.tenant_id.in_(scope.tenants))
        .scalar_subquery()
    )
    rows = fetch_all(session, (
        select(Concept.concept_id, Concept.canonical_name, Concept.normalized_name, Concept.tenant_id,
               Concept.source_owner, Concept.public_concept_id,
               aliases.label("aliases"), evidence.label("evidence"))
        .where(Concept.tenant_id.in_(scope.tenants))
        .order_by(Concept.normalized_name, Concept.tenant_id)
    ))
    for row in rows:
        row["aliases"] = row["aliases"] or []     # no aliases or evidence comes back as NULL
        row["evidence"] = row["evidence"] or []
    return rows


# --- table: concept_aliases ---

def save_aliases(session: Session, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    upsert_rows(session, ConceptAlias, tenant, rows, update=update)


# --- table: concept_evidence ---

def save_evidence(session: Session, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    upsert_rows(session, ConceptEvidence, tenant, rows, update=update)


def select_evidence_counts(session: Session, tenant: str, concept_ids: list[str]) -> dict[str, int]:
    """concept_id -> number of different nodes that support it."""
    rows = fetch_all(session, (
        select(ConceptEvidence.concept_id, func.count(ConceptEvidence.node_id.distinct()).label("n"))
        .where(ConceptEvidence.tenant_id == tenant, ConceptEvidence.concept_id.in_(concept_ids))
        .group_by(ConceptEvidence.concept_id)
    ))
    return {r["concept_id"]: r["n"] for r in rows}


def select_document_concepts(session: Session, tenant: str, document_id: str) -> list[dict]:
    """The concepts a document gives evidence for, with how many aliases each has."""
    alias_count = (
        select(func.count())
        .where(ConceptAlias.tenant_id == Concept.tenant_id, ConceptAlias.concept_id == Concept.concept_id)
        .scalar_subquery()
    )
    return fetch_all(session, (
        select(Concept.concept_id, Concept.canonical_name, alias_count.label("aliases"))
        .join(ConceptEvidence, (Concept.concept_id == ConceptEvidence.concept_id)
              & (Concept.tenant_id == ConceptEvidence.tenant_id))
        .where(ConceptEvidence.tenant_id == tenant, ConceptEvidence.document_id == document_id)
        .distinct()
    ))


# --- table: node_concepts ---

def save_node_concepts(session: Session, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    upsert_rows(session, NodeConcept, tenant, rows, update=update)


def select_concept_links(session: Session, scope: Scope) -> list[dict]:
    """node -> concept key. A private concept row linked to a public one shares the public key."""
    return fetch_all(session, (
        select(NodeConcept.node_id,
               func.coalesce(Concept.public_concept_id, Concept.concept_id).label("concept_key"),
               Concept.canonical_name)
        .join(Concept, (Concept.concept_id == NodeConcept.concept_id) & (Concept.tenant_id == NodeConcept.tenant_id))
        .where(NodeConcept.tenant_id.in_(scope.tenants))
    ))


# --- table: review_events ---

def save_reviews(session: Session, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    upsert_rows(session, ReviewEvent, tenant, rows, update=update)


def select_reviewed(session: Session, tenant: str, document_id: str) -> set[tuple[str, str]]:
    rows = fetch_all(session, select(ReviewEvent.kind, ReviewEvent.subject_id).where(
        ReviewEvent.tenant_id == tenant,
        ReviewEvent.document_id == document_id,
    ))
    return {(r["kind"], r["subject_id"]) for r in rows}
