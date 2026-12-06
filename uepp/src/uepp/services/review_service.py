"""Optional review queue (V5 stage 3c). It is computed on demand; a row is written only when someone acts."""
from uepp.repositories.concepts import save_reviews, select_document_concepts, select_evidence_counts, select_reviewed
from uepp.repositories.documents import select_document
from uepp.core.errors import InvalidInput, NotFound
from uepp.core.ids import make_id
from uepp.core.tenant import Scope, ownership
from uepp.core.tracing import traceable
from uepp.ingestion.context import Services


@traceable
def build_qa_queue(services: Services, scope: Scope, document_id: str) -> list[dict]:
    """Concepts with thin evidence or unusual merges that nobody has reviewed yet."""
    budget = services.config.budgets["concepts"]
    with services.db.session() as session:
        document = select_document(session, scope, document_id)
        if not document:
            raise NotFound("Document not found")
        tenant = document["tenant_id"]
        found = select_document_concepts(session, tenant, document_id)
        counts = select_evidence_counts(session, tenant, [c["concept_id"] for c in found])
        done = select_reviewed(session, scope.tenant_id, document_id)
    queue = []
    for concept in sorted(found, key=lambda c: c["canonical_name"]):
        reasons = []
        if counts.get(concept["concept_id"], 0) < budget["qa_min_evidence"]:
            reasons.append("low_evidence")
        if concept["aliases"] > budget["qa_max_aliases"]:
            reasons.append("unusual_merge")
        queue += [{"kind": reason, "subject_id": concept["concept_id"], "name": concept["canonical_name"]}
                  for reason in reasons if (reason, concept["concept_id"]) not in done]
    return queue


@traceable
def record_review(services: Services, scope: Scope, document_id: str, *, kind: str, subject_id: str,
                  reviewer: str, outcome: str) -> str:
    if not reviewer.strip() or not outcome.strip():
        raise InvalidInput("A review needs a reviewer and an outcome")
    with services.db.session() as session:
        document = select_document(session, scope, document_id)
        if not document:
            raise NotFound("Document not found")
        event_id = make_id(scope.tenant_id, document_id, kind, subject_id, reviewer)
        save_reviews(session, scope.tenant_id, [{
            "event_id": event_id, **ownership(document), "document_id": document_id, "kind": kind,
            "subject_id": subject_id, "detail": {}, "status": "reviewed", "reviewer": reviewer, "outcome": outcome,
        }])
    return event_id
