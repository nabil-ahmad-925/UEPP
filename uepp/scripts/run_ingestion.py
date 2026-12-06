"""Run or resume one ingestion run."""
import argparse

from _common import services

from uepp.core.tenant import Scope
from uepp.ingestion.runner import run_ingestion
from uepp.services.ingestion_service import run_status

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run_id")
    parser.add_argument("--tenant", required=True, help='the document\'s tenant, or "public"')
    parser.add_argument("--force", action="store_true", help="reclaim a run left 'running' by a crashed worker")
    parser.add_argument("--stop-after", choices=["2", "3a", "3b", "3c", "4", "5"], help="for example 2 for M1 only")
    args = parser.parse_args()
    app, scope = services(), Scope(args.tenant)
    run_ingestion(app, scope, args.run_id, force=args.force, stop_after=args.stop_after)
    status = run_status(app, scope, args.run_id)
    print(f"status={status['status']} stage_done={status['stage_done']} gaps={status['gaps']}")
