#!/usr/bin/env bash
# Starts the ingestion API (port 8000) using the same dev secret as the frontend.
set -euo pipefail
cd "$(dirname "$0")"
set -a; source .env.local; set +a
cd ../uepp
export UEPP_SUPABASE_JWKS_URL=""
exec uv run uvicorn uepp.main_ingestion:app --reload --port "${UEPP_API_PORT:-8000}"
