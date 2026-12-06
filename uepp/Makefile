install:
	uv sync
db:
	docker compose up -d --wait postgres paradedb
migrate:
	uv run python scripts/migrate.py
ingestion:
	uv run uvicorn uepp.main_ingestion:app --reload
search:
	uv run uvicorn uepp.main_search:app --reload --port 8001
test:
	uv run pytest -q
openapi:
	uv run python scripts/export_openapi.py
.PHONY: install db migrate ingestion search test openapi
