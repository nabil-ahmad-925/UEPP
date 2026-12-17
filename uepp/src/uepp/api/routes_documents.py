from uuid import UUID

from fastapi import APIRouter, Depends, Query

from uepp.api.deps import get_current_user, get_services, get_tenant
from uepp.core.errors import NotFound
from uepp.core.tenant import Principal, Scope
from uepp.ingestion.context import Services
from uepp.repositories.browse import (
    select_clause_page, select_concept_mentions, select_concept_page, select_gap_page, select_relationship_page,
)
from uepp.repositories.documents import (
    select_document, select_document_counts, select_visible_documents, update_document_short_name,
)
from uepp.repositories.nodes import select_node_page
from uepp.repositories.runs import select_latest_runs
from uepp.schemas.api import (
    ClauseClasses, ClauseDecided, ClauseDecision, DeleteResponse, DocumentListItem, DocumentUpdate, DocumentUpdated,
    ErrorResponse, ItemPage, NodePage,
)
from uepp.services import clause_review_service
from uepp.services.deletion_service import delete_document
from uepp.services.ingestion_service import run_status

router = APIRouter(responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409)})


@router.get("/documents", response_model=list[DocumentListItem])
def list_documents(scope: Scope = Depends(get_tenant), services: Services = Depends(get_services)):
    """Every visible document with the state of its newest run, newest upload first."""
    with services.db.session() as session:
        documents = {d["document_id"]: d for d in select_visible_documents(session, scope)}
        runs = select_latest_runs(session, scope)
        counts = select_document_counts(session, scope)
        run_ids = [run.run_id for run in runs if run.document_id in documents]
    items = []
    for run_id in run_ids:
        run = run_status(services, scope, run_id)
        document = documents[run["document_id"]]
        items.append({"document_id": document["document_id"], "title": document["title"],
                      "file_name": document["file_name"], "edition": document["edition"],
                      "pages": counts.get(run["document_id"], {}).get("pages", 0),
                      "nodes": counts.get(run["document_id"], {}).get("nodes", 0),
                      "created_at": document["created_at"], "run": run})
    return items


@router.patch("/documents/{document_id}", response_model=DocumentUpdated)
def update_document(
    document_id: UUID, body: DocumentUpdate,
    scope: Scope = Depends(get_tenant), services: Services = Depends(get_services),
):
    """Set the name other manuals use for this one. The next ingested document links to it by that name."""
    short_name = (body.short_name or "").strip() or None
    with services.db.session() as session:
        if not update_document_short_name(session, scope.tenant_id, str(document_id), short_name):
            raise NotFound("Document not found")
        document = select_document(session, scope, str(document_id))
    return {"document_id": document["document_id"], "title": document["title"], "short_name": document["short_name"]}


@router.get("/documents/{document_id}/nodes", response_model=NodePage)
def list_nodes(
    document_id: UUID,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    kind: str | None = Query(None, max_length=30),
    q: str | None = Query(None, max_length=200, description="Text the node must contain"),
    scope: Scope = Depends(get_tenant),
    services: Services = Depends(get_services),
):
    """One page of a document's source nodes, in reading order."""
    with services.db.session() as session:
        if not select_document(session, scope, str(document_id)):
            raise NotFound("Document not found")
        total, nodes = select_node_page(session, scope, str(document_id), offset=offset, limit=limit,
                                        kind=kind, text=q or None)
    return {"total": total, "offset": offset, "limit": limit, "nodes": nodes}


def _page(document_id: UUID, scope: Scope, services: Services, read, offset: int, limit: int, **filters) -> dict:
    """Run one of the page queries for a document the caller can see."""
    with services.db.session() as session:
        if not select_document(session, scope, str(document_id)):
            raise NotFound("Document not found")
        total, items, facets = read(session, scope, str(document_id), offset=offset, limit=limit, **filters)
    return {"total": total, "offset": offset, "limit": limit, "items": items, "facets": facets}


@router.get("/documents/{document_id}/concepts", response_model=ItemPage)
def list_concepts(
    document_id: UUID, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500),
    q: str | None = Query(None, max_length=200), scope: Scope = Depends(get_tenant),
    services: Services = Depends(get_services),
):
    """The concepts found in a document, the most mentioned first."""
    return _page(document_id, scope, services, select_concept_page, offset, limit, text=q or None)


@router.get("/documents/{document_id}/concepts/{concept_id}", response_model=list[dict])
def list_concept_mentions(
    document_id: UUID, concept_id: UUID, scope: Scope = Depends(get_tenant),
    services: Services = Depends(get_services),
):
    """Where one concept is written in the document."""
    with services.db.session() as session:
        if not select_document(session, scope, str(document_id)):
            raise NotFound("Document not found")
        return select_concept_mentions(session, scope, str(document_id), str(concept_id))


@router.get("/documents/{document_id}/clauses", response_model=ItemPage)
def list_clauses(
    document_id: UUID, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500),
    view: str | None = Query(None, max_length=40, description="A requirement class, unresolved or not_a_rule"),
    why: str | None = Query(None, max_length=40, description="Why a clause is unresolved, e.g. no_rule"),
    q: str | None = Query(None, max_length=200), scope: Scope = Depends(get_tenant),
    services: Services = Depends(get_services),
):
    """The requirement clauses of a document in reading order."""
    return _page(document_id, scope, services, select_clause_page, offset, limit,
                 view=view or None, why=why or None, text=q or None)


@router.get("/documents/{document_id}/clause-classes", response_model=ClauseClasses)
def list_clause_classes(
    document_id: UUID, scope: Scope = Depends(get_tenant), services: Services = Depends(get_services),
):
    """The classes a reviewer can give a clause: the document's own, and "not_a_rule"."""
    return {"classes": clause_review_service.class_options(services, scope, str(document_id))}


@router.put("/documents/{document_id}/clauses/{clause_id}/decision", response_model=ClauseDecided)
def decide_clause(
    document_id: UUID, clause_id: UUID, body: ClauseDecision,
    user: Principal = Depends(get_current_user), services: Services = Depends(get_services),
):
    """Record who decided the class of a clause the pipeline could not classify. The gap closes."""
    return clause_review_service.decide(services, user, str(document_id), str(clause_id), body.decision, body.note)


@router.delete("/documents/{document_id}/clauses/{clause_id}/decision", response_model=ClauseDecided)
def clear_clause_decision(
    document_id: UUID, clause_id: UUID,
    user: Principal = Depends(get_current_user), services: Services = Depends(get_services),
):
    """Undo a decision. The clause becomes a gap again."""
    return clause_review_service.clear(services, user, str(document_id), str(clause_id))


@router.get("/documents/{document_id}/relationships", response_model=ItemPage)
def list_relationships(
    document_id: UUID, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500),
    type: str | None = Query(None, max_length=60), status: str | None = Query(None, max_length=60),
    q: str | None = Query(None, max_length=200), scope: Scope = Depends(get_tenant),
    services: Services = Depends(get_services),
):
    """The relationships found for a document, with both ends and the evidence."""
    return _page(document_id, scope, services, select_relationship_page, offset, limit,
                 relation_type=type or None, status=status or None, text=q or None)


@router.get("/documents/{document_id}/gaps", response_model=ItemPage)
def list_gaps(
    document_id: UUID, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500),
    kind: str | None = Query(None, max_length=60), q: str | None = Query(None, max_length=200),
    scope: Scope = Depends(get_tenant), services: Services = Depends(get_services),
):
    """What the pipeline could not settle for a document."""
    return _page(document_id, scope, services, select_gap_page, offset, limit, kind=kind or None, text=q or None)


@router.delete("/documents/{document_id}", response_model=DeleteResponse)
def remove_document(
    document_id: UUID, user: Principal = Depends(get_current_user), scope: Scope = Depends(get_tenant),
    services: Services = Depends(get_services),
):
    """Delete a file with all its nodes and everything built from them. 409 while it is being ingested."""
    return delete_document(services, user, scope, str(document_id))
