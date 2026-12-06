-- ParadeDB holds a search copy only.
CREATE EXTENSION IF NOT EXISTS pg_search;
CREATE TABLE IF NOT EXISTS search_nodes (
  node_id text PRIMARY KEY,
  tenant text NOT NULL,
  document_id text NOT NULL,
  edition text NOT NULL,
  text text NOT NULL
);
CREATE INDEX IF NOT EXISTS search_nodes_bm25 ON search_nodes
  USING bm25 (node_id, tenant, document_id, edition, text) WITH (key_field = 'node_id');
