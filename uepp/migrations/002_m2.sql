-- Columns follow V5 Section 9. Tenant is "public" for shared standards, otherwise the client id.
-- Row level security is enabled with no policies, so Supabase's public API cannot read these tables.
-- The backend connects with a database role that bypasses RLS and filters by tenant in every query.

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

