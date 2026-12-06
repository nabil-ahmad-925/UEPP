"""Register documents listed in a YAML manifest.

    - {path: files/hdm.pdf, title: Highway Design Manual, short_name: HDM, visibility: public}
"""
import argparse
from pathlib import Path

import yaml
from _common import services

from uepp.core.tenant import PUBLIC_TENANT, Principal, Scope
from uepp.ingestion.runner import run_ingestion
from uepp.services.document_service import register_document

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--tenant", required=True)
    parser.add_argument("--user", required=True)
    parser.add_argument("--register-only", action="store_true", help="do not start ingestion")
    args = parser.parse_args()
    app, principal = services(), Principal(args.tenant, args.user)
    for entry in yaml.safe_load(args.manifest.read_text()):
        path = args.manifest.parent / entry.pop("path")
        result = register_document(app, principal, path.read_bytes(), file_name=path.name, **entry)
        print(f"{result['title']}: document {result['document_id']} run {result['run_id']} "
              f"edition {result['edition']!r}{' (duplicate)' if result['duplicate'] else ''}")
        if not (result["duplicate"] or args.register_only):
            scope = Scope(PUBLIC_TENANT if result["visibility"] == "public" else args.tenant)
            print(f"  {run_ingestion(app, scope, result['run_id']).status}")
