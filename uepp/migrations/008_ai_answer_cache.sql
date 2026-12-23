-- Valid AI answers, reused when exactly the same question is asked again: same tenant, step, instructions,
-- answer format, model and input. Re-ingesting a file then costs almost nothing. Deleting a document deletes
-- the answers its runs saved.
CREATE TABLE IF NOT EXISTS ai_answer_cache (
  cache_key text PRIMARY KEY,
  tenant_id text NOT NULL,
  document_id uuid NOT NULL,
  step text NOT NULL,
  model text NOT NULL,
  answer jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ai_answer_cache_document_id_idx ON ai_answer_cache (document_id);
ALTER TABLE ai_answer_cache ENABLE ROW LEVEL SECURITY;
