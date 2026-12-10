-- A word-list manual can define a class by formatting alone (e.g. underlined text), so
-- requirement_clauses.class_basis gets a third value. Safe to re-run.
ALTER TABLE requirement_clauses DROP CONSTRAINT IF EXISTS requirement_clauses_class_basis_check;
ALTER TABLE requirement_clauses ADD CONSTRAINT requirement_clauses_class_basis_check
  CHECK (class_basis IN ('table_listing','defining_word','formatting'));
