-- A table is one node (kind 'table'); the whole table, with its rows and footnotes, is kept as JSON.
ALTER TABLE source_nodes ADD COLUMN IF NOT EXISTS table_json jsonb;
ALTER TABLE source_nodes DROP CONSTRAINT IF EXISTS source_nodes_kind_check;
ALTER TABLE source_nodes ADD CONSTRAINT source_nodes_kind_check
  CHECK (kind IN ('heading','paragraph','list_item','table_caption','table_row','footnote','concept','table'));
