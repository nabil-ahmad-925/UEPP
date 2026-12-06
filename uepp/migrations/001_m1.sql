-- Columns follow V5 Section 9. Tenant is "public" for shared standards, otherwise the client id.
-- Row level security is enabled with no policies, so Supabase's public API cannot read these tables.
-- The backend connects with a database role that bypasses RLS and filters by tenant in every query.
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS documents (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid NOT NULL,
  document_id uuid PRIMARY KEY,
  title text NOT NULL,
  short_name text,
  file_name text NOT NULL,
  storage_path text NOT NULL,
  sha256 text NOT NULL,
  edition text NOT NULL,
  edition_date text,
  supersedes_document_id uuid REFERENCES documents(document_id),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, sha256)
);
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS ingestion_runs (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid NOT NULL,   -- equals run_id
  run_id uuid PRIMARY KEY,
  document_id uuid NOT NULL REFERENCES documents(document_id),
  status text NOT NULL CHECK (status IN ('registered','running','failed','complete')),
  stage_done text,
  failed_stage text,
  error text,
  claim_token text,
  full_sections jsonb,               -- sections to analyse in full; null means the whole document
  started_at timestamptz,
  finished_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ingestion_runs_tenant_id_document_id_idx ON ingestion_runs (tenant_id, document_id);
ALTER TABLE ingestion_runs ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS document_pages (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid NOT NULL,
  page_id uuid PRIMARY KEY,
  document_id uuid NOT NULL REFERENCES documents(document_id),
  edition text NOT NULL,
  pdf_page integer NOT NULL,
  printed_page text,
  revision_date text,
  raw_text text NOT NULL,
  extraction_method text NOT NULL
);
CREATE INDEX IF NOT EXISTS document_pages_tenant_id_document_id_idx ON document_pages (tenant_id, document_id);
ALTER TABLE document_pages ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS source_nodes (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid NOT NULL,
  node_id uuid PRIMARY KEY,
  document_id uuid NOT NULL REFERENCES documents(document_id),
  edition text NOT NULL,
  doc_hash text NOT NULL,
  section_text_hash text NOT NULL,   -- sha256 of the original text of the node's whole section
  analysis_level text NOT NULL DEFAULT 'full' CHECK (analysis_level IN ('full','indexed')),
  ordinal integer NOT NULL,
  kind text NOT NULL CHECK (kind IN ('heading','paragraph','list_item','table_caption','table_row','footnote')),
  pdf_page integer NOT NULL,
  printed_page text,
  bbox jsonb NOT NULL,
  section_number text,
  section_path jsonb NOT NULL DEFAULT '[]',
  table_label text,                  -- table id
  row_key text,
  header_context jsonb NOT NULL DEFAULT '[]',
  footnote_ids jsonb NOT NULL DEFAULT '[]',
  cells jsonb NOT NULL DEFAULT '[]',
  raw_text text NOT NULL,
  clean_text text NOT NULL,
  formatting jsonb NOT NULL DEFAULT '[]',
  revision_date text,
  modal_words jsonb NOT NULL DEFAULT '[]',
  explicit_references jsonb NOT NULL DEFAULT '[]',
  role text,
  embedding vector,
  embedding_model text,
  bm25_synced_at timestamptz
);
CREATE INDEX IF NOT EXISTS source_nodes_tenant_id_document_id_ordinal_idx ON source_nodes (tenant_id, document_id, ordinal);
ALTER TABLE source_nodes ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS requirement_clauses (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid NOT NULL,
  clause_id uuid PRIMARY KEY,
  node_id uuid NOT NULL REFERENCES source_nodes(node_id),
  document_id uuid NOT NULL REFERENCES documents(document_id),
  edition text NOT NULL,
  ordinal integer NOT NULL,
  clause_text text NOT NULL,
  start_pos integer NOT NULL,
  end_pos integer NOT NULL,
  is_bold boolean NOT NULL,
  is_underlined boolean NOT NULL,
  modal_word text,
  requirement_class text,
  class_basis text CHECK (class_basis IN ('table_listing','defining_word')),
  class_source text,
  class_status text NOT NULL
    CHECK (class_status IN ('SOURCE_DEFINED','EVIDENCE_SUPPORTED_INFERENCE','DISCOVERY_CANDIDATE','UNRESOLVED')),
  unresolved_reason text,
  matched_row_node_id uuid REFERENCES source_nodes(node_id),
  matched_table text,
  matched_index text,
  matched_subject text,
  matched_method jsonb,
  proposal_status text NOT NULL DEFAULT 'AI_PROPOSED' CHECK (proposal_status = 'AI_PROPOSED'),
  compliance_decision text CHECK (compliance_decision IS NULL)
);
CREATE INDEX IF NOT EXISTS requirement_clauses_tenant_id_document_id_idx ON requirement_clauses (tenant_id, document_id);
ALTER TABLE requirement_clauses ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS authority_models (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid NOT NULL,
  authority_model_id uuid PRIMARY KEY,
  document_id uuid NOT NULL REFERENCES documents(document_id),
  edition text NOT NULL,
  methods jsonb NOT NULL,
  order_of_use jsonb NOT NULL,
  evidence_types jsonb NOT NULL,
  cross_check jsonb NOT NULL,
  status text NOT NULL CHECK (status IN ('RESOLVED','UNRESOLVED')),
  unresolved_reason text,
  UNIQUE (tenant_id, document_id, edition)
);
ALTER TABLE authority_models ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS repair_log (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid NOT NULL,
  repair_id uuid PRIMARY KEY,
  node_id uuid NOT NULL REFERENCES source_nodes(node_id),
  document_id uuid NOT NULL REFERENCES documents(document_id),
  edition text NOT NULL,
  seq integer NOT NULL,
  repair_type text NOT NULL,
  start_pos integer NOT NULL,
  end_pos integer NOT NULL,
  before_text text NOT NULL,
  after_text text NOT NULL
);
CREATE INDEX IF NOT EXISTS repair_log_tenant_id_node_id_seq_idx ON repair_log (tenant_id, node_id, seq);
ALTER TABLE repair_log ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS processing_gaps (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid NOT NULL,
  gap_id uuid PRIMARY KEY,
  document_id uuid NOT NULL REFERENCES documents(document_id),
  stage text NOT NULL,
  step text NOT NULL,
  kind text NOT NULL,
  subject_id text NOT NULL,
  detail text NOT NULL
);
CREATE INDEX IF NOT EXISTS processing_gaps_tenant_id_ingestion_run_id_idx ON processing_gaps (tenant_id, ingestion_run_id);
ALTER TABLE processing_gaps ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS regression_runs (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid,
  regression_run_id uuid PRIMARY KEY,
  test_id text NOT NULL,
  input jsonb NOT NULL,
  expected jsonb NOT NULL,
  actual jsonb NOT NULL,
  passed boolean NOT NULL,
  missing_items jsonb NOT NULL DEFAULT '[]',
  wrong_items jsonb NOT NULL DEFAULT '[]',
  evidence jsonb,
  unresolved_issue text,
  run_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS regression_runs_test_id_idx ON regression_runs (test_id, run_at);
ALTER TABLE regression_runs ENABLE ROW LEVEL SECURITY;
