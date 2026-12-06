# UEPP: ingestion (M1 and M2)

Built from `01_architecture_ingestion_M1_M2.md` (implementation brief 1). Ingestion turns a PDF manual into
source nodes, requirement classes, concepts, typed relationships and processing gaps. The search app is a
health-check stub until brief 2.

## Run locally

```bash
uv sync
cp .env.example .env              # set auth, OPENAI_API_KEY and UEPP_EMBEDDING_MODEL
make db migrate                   # Postgres with pgvector, and ParadeDB, via Docker
make ingestion                    # http://127.0.0.1:8000/docs
```

Without the API: `scripts/seed_documents.py manifest.yaml --tenant T --user U` registers and ingests
(`--register-only` skips ingestion). `scripts/run_ingestion.py RUN_ID --tenant T` resumes a run
(`--stop-after 2` runs M1 only; `T` is `public` for shared standards).
`scripts/promote_sections.py RUN_ID SECTION... --tenant T` analyses more sections of a finished document.
`scripts/review.py DOCUMENT_ID --tenant T` lists the optional review queue or records a review.

## API (contract in `openapi.json`)

All routes except health need a Supabase JWT. The tenant (the client id) is read from `app_metadata.tenant_id`;
`public` is reserved and refused in tokens. A client reads its own rows and the shared `public` rows, and every user
of a client sees that client's documents. Uploading with `visibility=public` stores the document under tenant
`public` and needs `app_metadata.role = uepp_admin`.

| Route | Result |
|---|---|
| `POST /documents` (multipart: file, title, visibility, short_name, edition, edition_date, full_sections) | 201 and ingestion starts, or 200 with `duplicate: true` |
| `POST /documents/{id}/ingest` | 202; resumes a failed run. 409 while it is running |
| `GET /runs/{id}` | status, `stage_done`, failed stage, error type, gap counts |
| `GET /health` | `ok` |

`short_name` (for example HDM) lets a reference in one manual resolve into another.

## Tests

`make test` starts a throwaway Postgres with pgvector. Models and ParadeDB are replaced by scripted fakes and
all PDFs are synthetic, so the tests show that the code behaves as designed, not that it passes M1 or M2.
Done-criteria cases are logged to `tests/test_log.jsonl`. `tests/chains/evaluate.py` runs a LangSmith evaluation.

| Acceptance item | State |
|---|---|
| T01, T19 on UEPP's HDM, PPM and CADD files | not run: files needed |
| T02, T03, T04, T14 on labelled data | not run: labelled data needed |
| ParadeDB SQL (`tools/bm25_paradedb.py`, `migrations/paradedb/`) | not run against a ParadeDB server |
| Real model calls | not run; request shape and reply parsing checked offline |
| Docker image and compose | not built |
| Boundary 1 to 5 contracts | not written: need the signed-off documents |

## Choices made here that need confirmation

- **Schema** (`migrations/`) follows V5 Section 9. The migration files were edited in place, so they apply only to an
  empty database. `certified_rules`, `query_runs` and `coverage_gaps` are not created yet.
- **Analysis level** (V5 section 3): `full_sections` at upload limits pairs, relationships and condition trees to
  those sections and the ones under them; without it everything is analysed. Every node is still segmented, indexed
  and tagged. Promoting sections adds rows; a condition tree is rewritten only when it gains a new link.
- **Pair signals:** same section and parent-child are capped by `pairs.max_nodes_per_section`. The requirement-class
  signal pairs a classified clause with the passage that states its class rule.
- **Review:** nothing is written until someone records a review.
- **Condition trees** (V5 F02): one per requirement or exception, which is one model call each. A requirement is a
  node with a classified clause or the role requirement or exception. A tree with no linked relationship is stored as
  `EVIDENCE_SUPPORTED_INFERENCE`: its quotes and numbers are checked in code, its logic by no second check. Judgment
  wording and unclear AND/OR are recorded as processing gaps.
- **Classification links:** code adds `CLASSIFIED_AS` from a clause to its matched table row, so chains can follow it.
- **Relationship validation** (V5 F01): written pointers are recorded by code as `EXPLICIT_REFERENCE`. Stating
  wording is recognised by the patterns in `config/ingestion.yaml`. Governing use needs the quote check, every
  reasoning check and sufficient evidence. The reasoning check sees up to `verification.other_passages` other
  linked passages, so it can miss a conflict outside them.
- **Definitions chosen here:** `section_text_hash` is the SHA-256 of the original text of all nodes in the node's
  section; `table_label` is the table id; a class matched by code is stored as `class_status = SOURCE_DEFINED`.
- **Model ids** (`config/models.yaml`): OpenAI `gpt-6-luna`, `gpt-6.1-terra` and `gpt-6.1-sol` for small, mid and strong.
- **Embeddings** have no default. Stage 2 fails until a model is set. `hash-dev` is a non-semantic stand-in.
  Once the model is chosen, fix the vector dimension and add an HNSW index; until then similarity search is exact
  and will be slow on large corpora.
- **Repair types** and **pair weights and budgets** are starting values in `config/`.
- **Concept relations** (`DISTINCT_FROM`, `HAS_SUBTYPE`) are written to `relationships` in stage 3a with concept
  endpoints, and verified like other relationships.
- **Potential conflicts** are checked only between pairs of classified requirements (or pairs already proposed as
  conflicts), up to `conflicts.max_pairs`.
- **Search copy**: ParadeDB is written inside the stage 2 transaction, so a failure rolls the stage back.
- **Tracing** hides inputs and outputs (`UEPP_TRACE_MASK=true`), overriding any LangSmith variable, until the data
  policy is confirmed. Error messages are not masked.
- **Token issuer** is checked when `UEPP_SUPABASE_URL` or `UEPP_SUPABASE_JWT_ISSUER` is set.
- **PyMuPDF** is AGPL or commercially licensed; check which applies before deployment.

## Heuristics to check against the real manuals

Underline and table detection, headings, unruled tables, multi-column reading order, edition detection and the
subject match between a clause and an authority table row were written without the source files. Their thresholds
are in `config/ingestion.yaml`. Image-only pages are reported as gaps; there is no OCR.
