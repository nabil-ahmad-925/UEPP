-- UEPP ingestion: all table schemas in one file, for reading.
-- Generated from migrations/. The migrations remain the source of truth: change them, not this file.
--
-- Part 1 and 2: Supabase Postgres (18 tables). Part 3: ParadeDB (1 table), a different database,
-- so it is commented out here.
-- Tenant is "public" for shared standards, otherwise the client id.
-- Row level security is on with no policies; the backend role bypasses it and filters by tenant.

-- ===================== PART 1: SUPABASE, M1 =====================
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
  class_basis text CHECK (class_basis IN ('table_listing','defining_word','formatting')),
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

-- ===================== PART 2: SUPABASE, M2 =====================
CREATE TABLE IF NOT EXISTS concepts (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid NOT NULL,
  concept_id uuid PRIMARY KEY,
  canonical_name text NOT NULL,
  normalized_name text NOT NULL,
  description text,
  properties jsonb NOT NULL DEFAULT '[]',
  uncertainty text,
  public_concept_id uuid REFERENCES concepts(concept_id),
  UNIQUE (tenant_id, normalized_name)
);
ALTER TABLE concepts ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS concept_aliases (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid NOT NULL,
  alias_id uuid PRIMARY KEY,
  concept_id uuid NOT NULL REFERENCES concepts(concept_id),
  alias text NOT NULL,
  normalized_alias text NOT NULL,
  node_id uuid NOT NULL REFERENCES source_nodes(node_id),
  document_id uuid NOT NULL REFERENCES documents(document_id),
  quote text NOT NULL,
  review_status text NOT NULL DEFAULT 'unreviewed'
);
CREATE INDEX IF NOT EXISTS concept_aliases_tenant_id_concept_id_idx ON concept_aliases (tenant_id, concept_id);
ALTER TABLE concept_aliases ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS concept_evidence (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid NOT NULL,
  evidence_id uuid PRIMARY KEY,
  concept_id uuid NOT NULL REFERENCES concepts(concept_id),
  alias_id uuid REFERENCES concept_aliases(alias_id),
  node_id uuid NOT NULL REFERENCES source_nodes(node_id),
  document_id uuid NOT NULL REFERENCES documents(document_id),
  edition text NOT NULL,
  doc_hash text NOT NULL,
  location jsonb NOT NULL,
  quote text NOT NULL,
  reason text NOT NULL
);
CREATE INDEX IF NOT EXISTS concept_evidence_tenant_id_concept_id_idx ON concept_evidence (tenant_id, concept_id);
ALTER TABLE concept_evidence ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS node_concepts (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid NOT NULL,
  node_concept_id uuid PRIMARY KEY,
  node_id uuid NOT NULL REFERENCES source_nodes(node_id),
  concept_id uuid NOT NULL REFERENCES concepts(concept_id),
  document_id uuid NOT NULL REFERENCES documents(document_id),
  edition text NOT NULL,
  origin text NOT NULL CHECK (origin IN ('source','AI')),
  UNIQUE (tenant_id, node_id, concept_id)
);
CREATE INDEX IF NOT EXISTS node_concepts_tenant_id_concept_id_idx ON node_concepts (tenant_id, concept_id);
ALTER TABLE node_concepts ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS candidate_pairs (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid NOT NULL,
  pair_id uuid PRIMARY KEY,
  document_id uuid NOT NULL REFERENCES documents(document_id),
  source_node_id uuid NOT NULL REFERENCES source_nodes(node_id),
  target_node_id uuid NOT NULL REFERENCES source_nodes(node_id),
  signals jsonb NOT NULL,
  score real NOT NULL,
  status text NOT NULL CHECK (status IN ('candidate','classified','dropped')),
  based_on_unreviewed_concepts boolean NOT NULL,
  drop_reason text
);
CREATE INDEX IF NOT EXISTS candidate_pairs_tenant_id_document_id_idx ON candidate_pairs (tenant_id, document_id);
ALTER TABLE candidate_pairs ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS relationships (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid NOT NULL,
  relationship_id uuid PRIMARY KEY,
  document_id uuid NOT NULL REFERENCES documents(document_id),
  source_kind text NOT NULL CHECK (source_kind IN ('node','concept')),
  source_id uuid NOT NULL,
  target_kind text NOT NULL CHECK (target_kind IN ('node','concept')),
  target_id uuid NOT NULL,
  source_document_id uuid NOT NULL REFERENCES documents(document_id),
  source_edition text NOT NULL,
  target_document_id uuid NOT NULL REFERENCES documents(document_id),
  target_edition text NOT NULL,
  type text NOT NULL CHECK (type IN ('EXPLICIT_REFERENCE','DEFINES','DEPENDS_ON','APPLIES_TO','CONDITION_FOR','EXCEPTION_TO','MODIFIES_OR_LIMITS','QUALIFIED_BY','PROVIDES_METHOD','CLASSIFIED_AS','GOVERNED_BY','HAS_SUBTYPE','DISTINCT_FROM','POTENTIAL_CONFLICT','RELATED_TOPIC')),
  evidence_node_id uuid REFERENCES source_nodes(node_id),
  evidence_quote text NOT NULL,
  doc_hash text,
  location jsonb,
  conditions jsonb NOT NULL DEFAULT '[]',
  uncertainty text,
  confidence real,
  type_basis text NOT NULL CHECK (type_basis IN ('explicit_wording','inferred','unsupported')),
  verification jsonb,
  evidence_status text NOT NULL CHECK (evidence_status IN ('SOURCE_DEFINED','EVIDENCE_SUPPORTED_INFERENCE','DISCOVERY_CANDIDATE','UNRESOLVED')),
  status_reason text,
  usable_for_governing boolean NOT NULL,
  justification text,
  quote_verified text NOT NULL CHECK (quote_verified IN ('yes','no')),
  reasoning_verified text CHECK (reasoning_verified IN ('yes','no','unclear')),
  reasoning_note text,
  direction_verified text CHECK (direction_verified IN ('yes','no','unclear')),
  scope_verified text CHECK (scope_verified IN ('yes','no','unclear')),
  evidence_sufficiency text CHECK (evidence_sufficiency IN ('sufficient','conflicting','unresolved')),
  review_status text NOT NULL DEFAULT 'unreviewed',
  details jsonb NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS relationships_tenant_id_source_id_idx ON relationships (tenant_id, source_id);
CREATE INDEX IF NOT EXISTS relationships_tenant_id_target_id_idx ON relationships (tenant_id, target_id);
CREATE INDEX IF NOT EXISTS relationships_tenant_id_evidence_status_idx ON relationships (tenant_id, evidence_status);
ALTER TABLE relationships ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS applicability_rules (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid NOT NULL,
  rule_id uuid PRIMARY KEY,
  node_id uuid NOT NULL REFERENCES source_nodes(node_id),
  document_id uuid NOT NULL REFERENCES documents(document_id),
  edition text NOT NULL,
  relationship_ids jsonb NOT NULL,
  kind text NOT NULL CHECK (kind IN ('requirement','exception')),
  tree jsonb NOT NULL,               -- {"op":"ALL","items":[]} when no condition is stated
  rule_limit jsonb,
  logic_note text,                   -- set when the source leaves AND or OR unclear
  judgment_required boolean NOT NULL DEFAULT false,
  evidence_status text NOT NULL
    CHECK (evidence_status IN ('SOURCE_DEFINED','EVIDENCE_SUPPORTED_INFERENCE','DISCOVERY_CANDIDATE','UNRESOLVED')),
  proposal_status text NOT NULL DEFAULT 'AI_PROPOSED' CHECK (proposal_status = 'AI_PROPOSED')
);
ALTER TABLE applicability_rules ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS dependency_chains (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid NOT NULL,
  chain_id uuid PRIMARY KEY,
  document_id uuid NOT NULL REFERENCES documents(document_id),
  edition text NOT NULL,
  start_node_id uuid NOT NULL REFERENCES source_nodes(node_id),
  steps jsonb NOT NULL,              -- ordered [{node_id, relationship_id}]
  source_editions jsonb NOT NULL,
  strength text NOT NULL CHECK (strength IN ('SOURCE_DEFINED','EVIDENCE_SUPPORTED_INFERENCE','DISCOVERY_CANDIDATE','UNRESOLVED'))
);
ALTER TABLE dependency_chains ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS review_events (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid NOT NULL,
  event_id uuid PRIMARY KEY,
  document_id uuid NOT NULL REFERENCES documents(document_id),
  kind text NOT NULL,
  subject_id text NOT NULL,
  detail jsonb NOT NULL,
  status text NOT NULL DEFAULT 'open',
  reviewer text,
  outcome text,
  created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE review_events ENABLE ROW LEVEL SECURITY;

-- ===================== PART 3: PARADEDB (separate database) =====================
-- ParadeDB holds a search copy only.
-- CREATE EXTENSION IF NOT EXISTS pg_search;
-- CREATE TABLE IF NOT EXISTS search_nodes (
--   node_id text PRIMARY KEY,
--   tenant text NOT NULL,
--   document_id text NOT NULL,
--   edition text NOT NULL,
--   text text NOT NULL
-- );
-- CREATE INDEX IF NOT EXISTS search_nodes_bm25 ON search_nodes
--   USING bm25 (node_id, tenant, document_id, edition, text) WITH (key_field = 'node_id');
