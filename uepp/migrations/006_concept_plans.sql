-- The planning model's answer for each page, kept so a resumed stage 2 does not ask the model again.
CREATE TABLE IF NOT EXISTS concept_plans (
  tenant_id text NOT NULL,
  source_owner text NOT NULL,
  ingestion_run_id uuid NOT NULL,
  plan_id uuid PRIMARY KEY,
  document_id uuid NOT NULL REFERENCES documents(document_id),
  page_id text NOT NULL,
  question_hash text NOT NULL,   -- hash of the question, the instructions and the model: a changed one is asked again
  answer jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS concept_plans_tenant_id_document_id_idx ON concept_plans (tenant_id, document_id);
CREATE INDEX IF NOT EXISTS concept_plans_document_id_idx ON concept_plans (document_id);
ALTER TABLE concept_plans ENABLE ROW LEVEL SECURITY;
