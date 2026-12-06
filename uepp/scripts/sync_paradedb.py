"""Rebuild the ParadeDB search copy of one document from Supabase."""
import argparse

from _common import services

from uepp.repositories.documents import select_document
from uepp.repositories.nodes import select_document_nodes, update_bm25_synced
from uepp.core.tenant import Scope
from uepp.services.index_service import build_bm25_index

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("document_id")
    parser.add_argument("--tenant", required=True)
    args = parser.parse_args()
    app, scope = services(), Scope(args.tenant)
    with app.db.session() as session:
        document = select_document(session, scope, args.document_id)
        if not document:
            raise SystemExit("document not found")
        tenant = document["tenant_id"]
        nodes = select_document_nodes(session, tenant, args.document_id)
        build_bm25_index(app, tenant, nodes)
        update_bm25_synced(session, tenant, [n["node_id"] for n in nodes])
    print(f"synced {len(nodes)} nodes")
