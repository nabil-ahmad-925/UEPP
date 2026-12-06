# Local upload client

Upload a PDF and watch its ingestion. For local development only.

```bash
cd uepp
docker start uepp-local-postgres      # local database
docker compose up -d --wait paradedb
uv run python ../client/server.py     # starts the API (8000) and the page (5173)
```

Open http://127.0.0.1:5173.

- The percentage counts completed stages out of 8. Stages take different times, so it moves in uneven steps.
- Uploads go to tenant `trial`. The server creates its own token, so there is no login.
- The settings in `uepp/.env` decide which database, storage and models are used.
