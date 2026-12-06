"""Write the ingestion API contract to openapi.json."""
import json
from pathlib import Path

from uepp.main_ingestion import app

if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1] / "openapi.json"
    path.write_text(json.dumps(app.openapi(), indent=2) + "\n")
    print(path.name)
