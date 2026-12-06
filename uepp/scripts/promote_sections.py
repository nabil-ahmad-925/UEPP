"""Analyse more sections of a finished document, then run stages 4 to 6 for them."""
import argparse

from _common import services

from uepp.core.tenant import Scope
from uepp.ingestion.runner import run_ingestion
from uepp.services.analysis_service import promote_sections

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run_id")
    parser.add_argument("sections", nargs="+")
    parser.add_argument("--tenant", required=True, help='the document\'s tenant, or "public"')
    args = parser.parse_args()
    app, scope = services(), Scope(args.tenant)
    count = promote_sections(app, scope, args.run_id, args.sections)
    print(f"{count} nodes promoted")
    if count:
        print(run_ingestion(app, scope, args.run_id).status)
