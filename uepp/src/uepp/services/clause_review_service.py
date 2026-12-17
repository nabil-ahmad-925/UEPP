"""A person decides the class of a clause the pipeline could not classify (processing gaps "ambiguous_class")."""
from uepp.core.errors import Conflict, InvalidInput, NotFound
from uepp.core.ids import make_id
from uepp.core.tenant import Principal, Scope
from uepp.ingestion.context import Services
from uepp.repositories.clause_reviews import (
    KIND, delete_decision, save_decision, select_decision, select_own_clause,
)
from uepp.repositories.clauses import select_authority_model
from uepp.repositories.documents import select_document
from uepp.repositories.gaps import delete_gaps, save_gaps
from uepp.services.classification_service import NOT_A_RULE

NOT_A_RULE_DECISION = "not_a_rule"
GAP_KIND = "ambiguous_class"


def class_options(services: Services, scope: Scope, document_id: str) -> list[str]:
    """The classes the document's own authority model defines, plus "not a rule"."""
    with services.db.session() as session:
        document = select_document(session, scope, document_id)
        if not document:
            raise NotFound("Document not found")
        model = select_authority_model(session, document["tenant_id"], document_id)
    classes = sorted({m["requirement_class"] for m in (model or {}).get("methods", []) if m.get("requirement_class")})
    return [*classes, NOT_A_RULE_DECISION]


def decide(services: Services, user: Principal, document_id: str, clause_id: str, decision: str, note: str) -> dict:
    if decision not in class_options(services, Scope(user.tenant_id), document_id):
        raise InvalidInput(f"Decision must be one of the document's classes or {NOT_A_RULE_DECISION!r}")
    with services.db.session() as session:
        clause = _unresolved_clause(session, user, document_id, clause_id)
        save_decision(session, user.tenant_id, {
            "event_id": make_id(document_id, KIND, clause_id), "document_id": document_id,
            "source_owner": clause["source_owner"], "ingestion_run_id": clause["ingestion_run_id"],
            "kind": KIND, "subject_id": clause_id, "status": "decided", "reviewer": user.user_id,
            "outcome": decision,
            "detail": {"note": note.strip()[:1000], "proposed_class": clause["requirement_class"],
                       "unresolved_reason": clause["unresolved_reason"]},
        })
        delete_gaps(session, user.tenant_id, GAP_KIND, [clause_id])   # decided: no longer a gap
    return {"clause_id": clause_id, "decision": decision, "note": note.strip()[:1000], "reviewer": user.user_id}


def clear(services: Services, user: Principal, document_id: str, clause_id: str) -> dict:
    """Undo a decision. The clause goes back to being a gap, if it is still unresolved."""
    with services.db.session() as session:
        clause = _unresolved_clause(session, user, document_id, clause_id)
        if not select_decision(session, user.tenant_id, document_id, clause_id):
            raise NotFound("No decision to clear")
        delete_decision(session, user.tenant_id, document_id, clause_id)
        reason = clause["unresolved_reason"] or ""
        if not reason.startswith(NOT_A_RULE):
            save_gaps(session, user.tenant_id, [{
                "gap_id": make_id(clause["ingestion_run_id"], GAP_KIND, "", clause_id),
                "source_owner": clause["source_owner"], "ingestion_run_id": clause["ingestion_run_id"],
                "document_id": document_id, "stage": "6", "step": "classify_requirement", "kind": GAP_KIND,
                "subject_id": clause_id, "detail": reason[:1000],
            }], update=False)
    return {"clause_id": clause_id, "decision": None}


def _unresolved_clause(session, user: Principal, document_id: str, clause_id: str) -> dict:
    clause = select_own_clause(session, user.tenant_id, document_id, clause_id)
    if not clause:
        raise NotFound("Clause not found")
    if clause["class_status"] != "UNRESOLVED":
        raise Conflict("The pipeline already classified this clause")
    return clause
