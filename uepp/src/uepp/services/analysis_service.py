"""Full or indexed analysis (V5 section 3): relationships are analysed first for chosen sections."""
from uepp.repositories.nodes import select_document_nodes, update_full_analysis
from uepp.repositories.runs import select_run, update_run_reopened
from uepp.core.errors import Conflict, NotFound
from uepp.core.tenant import Scope
from uepp.core.tracing import traceable
from uepp.ingestion.context import Services
from uepp.schemas.enums import RunStatus

REOPEN_AFTER = "3c"  # stages 4 to 6 run again


def in_sections(section_number: str | None, sections: list[str] | None) -> bool:
    """True when the section is one of those listed or lies under one. No list means everything."""
    if not sections:
        return True
    number = section_number or ""
    return any(number == s or number.startswith((f"{s}.", f"{s}(", f"{s}-")) for s in sections)


def analysis_level(section_number: str | None, sections: list[str] | None) -> str:
    return "full" if in_sections(section_number, sections) else "indexed"


@traceable
def promote_sections(services: Services, scope: Scope, run_id: str, sections: list[str]) -> int:
    """Mark more sections for full analysis and reopen a complete run. Returns the nodes promoted."""
    with services.db.session() as session:
        run = select_run(session, scope, run_id)
        if not run or run.tenant_id != scope.tenant_id:
            raise NotFound("Run not found")
        if run.status != RunStatus.COMPLETE:
            raise Conflict("Only a complete run can be reopened")
        nodes = select_document_nodes(session, run.tenant_id, run.document_id)
        promoted = [n["node_id"] for n in nodes
                    if n["analysis_level"] == "indexed" and in_sections(n["section_number"], sections)]
        if promoted:
            update_full_analysis(session, run.tenant_id, promoted)
            update_run_reopened(session, run.tenant_id, run_id, REOPEN_AFTER,
                                sorted({*(run.full_sections or []), *sections}))
    return len(promoted)
