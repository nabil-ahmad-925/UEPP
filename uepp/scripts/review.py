"""List the optional review queue of a document, or record that someone reviewed an item."""
import argparse

from _common import services

from uepp.core.tenant import Scope
from uepp.services.review_service import build_qa_queue, record_review

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("document_id")
    parser.add_argument("--tenant", required=True)
    parser.add_argument("--record", nargs=4, metavar=("KIND", "SUBJECT_ID", "REVIEWER", "OUTCOME"))
    args = parser.parse_args()
    app, scope = services(), Scope(args.tenant)
    if args.record:
        kind, subject, reviewer, outcome = args.record
        print(record_review(app, scope, args.document_id, kind=kind, subject_id=subject,
                            reviewer=reviewer, outcome=outcome))
    else:
        for item in build_qa_queue(app, scope, args.document_id):
            print(item["kind"], item["subject_id"], item["name"])
