-- A node can now be a whole concept that runs over several pages (kind 'concept'), with the page it ends on.
ALTER TABLE source_nodes ADD COLUMN IF NOT EXISTS page_end integer;
ALTER TABLE source_nodes DROP CONSTRAINT IF EXISTS source_nodes_kind_check;
ALTER TABLE source_nodes ADD CONSTRAINT source_nodes_kind_check
  CHECK (kind IN ('heading','paragraph','list_item','table_caption','table_row','footnote','concept')) NOT VALID;
  -- NOT VALID: on a re-run, rows of kinds added later (007: 'table') are already there; 007 sets the full list.
ALTER TABLE source_nodes ADD COLUMN IF NOT EXISTS heading_end integer NOT NULL DEFAULT 0;  -- where the concept's own heading ends in clean_text
