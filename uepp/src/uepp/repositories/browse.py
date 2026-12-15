"""Read-only pages of the results, for the review screens. Each returns (total, items, facets)."""
from sqlalchemy import ARRAY, Select, Text, and_, func, literal, or_, select
from sqlalchemy.orm import Session, aliased

from uepp.core.tenant import Scope
from uepp.repositories.base import fetch_all
from uepp.repositories.models import (
    Concept, ConceptAlias, ConceptEvidence, NodeConcept, ProcessingGap, Relationship, RequirementClause, SourceNode,
)

Facets = dict[str, dict[str, int]]
NOT_A_RULE = "not a rule%"


def _page(session: Session, query: Select, offset: int, limit: int) -> tuple[int, list[dict]]:
    total = session.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    return total, fetch_all(session, query.offset(offset).limit(limit))


def _counts(session: Session, column, *conditions) -> dict[str, int]:
    rows = fetch_all(session, select(column.label("key"), func.count().label("n")).where(*conditions).group_by(column))
    return {str(r["key"]): r["n"] for r in rows if r["key"] is not None}


# --- concepts ---

def select_concept_page(session: Session, scope: Scope, document_id: str, *, offset: int, limit: int,
                        text: str | None) -> tuple[int, list[dict], Facets]:
    """Concepts with evidence in this document. Aliases exist only for names merged into another concept."""
    evidence = (
        select(ConceptEvidence.concept_id, func.count(ConceptEvidence.node_id.distinct()).label("nodes"))
        .where(ConceptEvidence.tenant_id.in_(scope.tenants), ConceptEvidence.document_id == document_id)
        .group_by(ConceptEvidence.concept_id).subquery()
    )
    aliases = (
        select(ConceptAlias.concept_id, func.array_agg(ConceptAlias.alias.distinct()).label("aliases"))
        .where(ConceptAlias.tenant_id.in_(scope.tenants), ConceptAlias.document_id == document_id)
        .group_by(ConceptAlias.concept_id).subquery()
    )
    tagged = (
        select(NodeConcept.concept_id, func.count(NodeConcept.node_id.distinct()).label("nodes"))
        .where(NodeConcept.tenant_id.in_(scope.tenants), NodeConcept.document_id == document_id)
        .group_by(NodeConcept.concept_id).subquery()
    )
    mentions = func.coalesce(tagged.c.nodes, evidence.c.nodes)
    query = (
        select(Concept.concept_id, Concept.canonical_name, Concept.description, Concept.uncertainty,
               func.coalesce(aliases.c.aliases, literal([], ARRAY(Text))).label("aliases"),
               mentions.label("mentions"))
        .select_from(Concept).join(evidence, evidence.c.concept_id == Concept.concept_id)
        .outerjoin(aliases, aliases.c.concept_id == Concept.concept_id)
        .outerjoin(tagged, tagged.c.concept_id == Concept.concept_id)
        .where(Concept.tenant_id.in_(scope.tenants))
        .order_by(mentions.desc(), Concept.canonical_name, Concept.concept_id)
    )
    if text:
        query = query.where(or_(Concept.canonical_name.icontains(text, autoescape=True),
                                Concept.description.icontains(text, autoescape=True)))
    total, items = _page(session, query, offset, limit)
    return total, items, {}


def select_concept_mentions(session: Session, scope: Scope, document_id: str, concept_id: str) -> list[dict]:
    """Where a concept is written in the document: the quote, the name used there and the node."""
    return fetch_all(session, (
        select(func.coalesce(ConceptAlias.alias, Concept.canonical_name).label("alias"), ConceptEvidence.quote,
               ConceptEvidence.reason, SourceNode.node_id, SourceNode.ordinal, SourceNode.pdf_page,
               SourceNode.section_number)
        .select_from(ConceptEvidence)
        .join(SourceNode, SourceNode.node_id == ConceptEvidence.node_id)
        .join(Concept, Concept.concept_id == ConceptEvidence.concept_id)
        .outerjoin(ConceptAlias, ConceptAlias.alias_id == ConceptEvidence.alias_id)
        .where(ConceptEvidence.tenant_id.in_(scope.tenants), ConceptEvidence.document_id == document_id,
               ConceptEvidence.concept_id == concept_id)
        .order_by(SourceNode.ordinal).limit(200)
    ))


# --- rules (requirement clauses) ---

def _clause_view(view: str):
    if view == "unresolved":
        return and_(RequirementClause.class_status == "UNRESOLVED",
                    ~func.coalesce(RequirementClause.unresolved_reason, "").ilike(NOT_A_RULE))
    if view == "not_a_rule":
        return func.coalesce(RequirementClause.unresolved_reason, "").ilike(NOT_A_RULE)
    return RequirementClause.requirement_class == view


def select_clause_page(session: Session, scope: Scope, document_id: str, *, offset: int, limit: int,
                       view: str | None, text: str | None) -> tuple[int, list[dict], Facets]:
    base = [RequirementClause.tenant_id.in_(scope.tenants), RequirementClause.document_id == document_id]
    query = (
        select(RequirementClause.clause_id, RequirementClause.clause_text, RequirementClause.requirement_class,
               RequirementClause.class_basis, RequirementClause.class_status, RequirementClause.unresolved_reason,
               RequirementClause.modal_word, RequirementClause.is_bold, RequirementClause.is_underlined,
               RequirementClause.matched_subject, SourceNode.ordinal, SourceNode.pdf_page, SourceNode.section_number)
        .join(SourceNode, SourceNode.node_id == RequirementClause.node_id)
        .where(*base).order_by(SourceNode.ordinal, RequirementClause.ordinal)
    )
    if view:
        query = query.where(_clause_view(view))
    if text:
        query = query.where(RequirementClause.clause_text.icontains(text, autoescape=True))
    total, items = _page(session, query, offset, limit)

    facets: dict[str, int] = _counts(session, RequirementClause.requirement_class, *base)
    for name in ("unresolved", "not_a_rule"):
        n = session.scalar(select(func.count()).where(*base, _clause_view(name))) or 0
        if n:
            facets[name] = n
    return total, items, {"view": facets}


# --- relationships ---

def select_relationship_page(session: Session, scope: Scope, document_id: str, *, offset: int, limit: int,
                             relation_type: str | None, status: str | None,
                             text: str | None) -> tuple[int, list[dict], Facets]:
    base = [Relationship.tenant_id.in_(scope.tenants), Relationship.document_id == document_id]
    source_node, target_node = aliased(SourceNode), aliased(SourceNode)
    source_concept, target_concept = aliased(Concept), aliased(Concept)
    query = (
        select(Relationship.relationship_id, Relationship.type, Relationship.evidence_status,
               Relationship.status_reason, Relationship.usable_for_governing, Relationship.confidence,
               Relationship.evidence_quote, Relationship.justification, Relationship.reasoning_note,
               Relationship.source_kind, Relationship.target_kind,
               func.coalesce(source_node.clean_text, source_concept.canonical_name).label("source_text"),
               source_node.section_number.label("source_section"), source_node.pdf_page.label("source_page"),
               func.coalesce(target_node.clean_text, target_concept.canonical_name).label("target_text"),
               target_node.section_number.label("target_section"), target_node.pdf_page.label("target_page"))
        .select_from(Relationship)
        .outerjoin(source_node, and_(Relationship.source_kind == "node", source_node.node_id == Relationship.source_id))
        .outerjoin(source_concept, and_(Relationship.source_kind == "concept",
                                        source_concept.concept_id == Relationship.source_id))
        .outerjoin(target_node, and_(Relationship.target_kind == "node", target_node.node_id == Relationship.target_id))
        .outerjoin(target_concept, and_(Relationship.target_kind == "concept",
                                        target_concept.concept_id == Relationship.target_id))
        .where(*base).order_by(Relationship.type, Relationship.relationship_id)
    )
    if relation_type:
        query = query.where(Relationship.type == relation_type)
    if status:
        query = query.where(Relationship.evidence_status == status)
    if text:
        query = query.where(or_(Relationship.evidence_quote.icontains(text, autoescape=True),
                                Relationship.justification.icontains(text, autoescape=True)))
    total, items = _page(session, query, offset, limit)
    return total, items, {"type": _counts(session, Relationship.type, *base),
                          "status": _counts(session, Relationship.evidence_status, *base)}


# --- processing gaps ---

def select_gap_page(session: Session, scope: Scope, document_id: str, *, offset: int, limit: int,
                    kind: str | None, text: str | None) -> tuple[int, list[dict], Facets]:
    base = [ProcessingGap.tenant_id.in_(scope.tenants), ProcessingGap.document_id == document_id]
    query = (
        select(ProcessingGap.gap_id, ProcessingGap.stage, ProcessingGap.step, ProcessingGap.kind,
               ProcessingGap.subject_id, ProcessingGap.detail)
        .where(*base).order_by(ProcessingGap.stage, ProcessingGap.step, ProcessingGap.kind, ProcessingGap.subject_id)
    )
    if kind:
        query = query.where(ProcessingGap.kind == kind)
    if text:
        query = query.where(ProcessingGap.detail.icontains(text, autoescape=True))
    total, items = _page(session, query, offset, limit)
    return total, items, {"kind": _counts(session, ProcessingGap.kind, *base)}
