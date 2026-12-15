-- Deleting a document checks, for every node and document removed, the tables that point at it.
-- Without an index on the pointing column each of those checks reads the whole table.
CREATE INDEX IF NOT EXISTS candidate_pairs_source_node_id_idx ON candidate_pairs (source_node_id);
CREATE INDEX IF NOT EXISTS candidate_pairs_target_node_id_idx ON candidate_pairs (target_node_id);
CREATE INDEX IF NOT EXISTS concept_evidence_node_id_idx ON concept_evidence (node_id);
CREATE INDEX IF NOT EXISTS concept_evidence_document_id_idx ON concept_evidence (document_id);
CREATE INDEX IF NOT EXISTS concept_evidence_alias_id_idx ON concept_evidence (alias_id);
CREATE INDEX IF NOT EXISTS concept_aliases_node_id_idx ON concept_aliases (node_id);
CREATE INDEX IF NOT EXISTS concept_aliases_document_id_idx ON concept_aliases (document_id);
CREATE INDEX IF NOT EXISTS node_concepts_node_id_idx ON node_concepts (node_id);
CREATE INDEX IF NOT EXISTS node_concepts_document_id_idx ON node_concepts (document_id);
CREATE INDEX IF NOT EXISTS requirement_clauses_node_id_idx ON requirement_clauses (node_id);
CREATE INDEX IF NOT EXISTS requirement_clauses_matched_row_node_id_idx ON requirement_clauses (matched_row_node_id);
CREATE INDEX IF NOT EXISTS repair_log_node_id_idx ON repair_log (node_id);
CREATE INDEX IF NOT EXISTS repair_log_document_id_idx ON repair_log (document_id);
CREATE INDEX IF NOT EXISTS processing_gaps_document_id_idx ON processing_gaps (document_id);
CREATE INDEX IF NOT EXISTS review_events_document_id_idx ON review_events (document_id);
CREATE INDEX IF NOT EXISTS relationships_document_id_idx ON relationships (document_id);
CREATE INDEX IF NOT EXISTS relationships_source_document_id_idx ON relationships (source_document_id);
CREATE INDEX IF NOT EXISTS relationships_target_document_id_idx ON relationships (target_document_id);
CREATE INDEX IF NOT EXISTS relationships_evidence_node_id_idx ON relationships (evidence_node_id);
CREATE INDEX IF NOT EXISTS applicability_rules_node_id_idx ON applicability_rules (node_id);
CREATE INDEX IF NOT EXISTS applicability_rules_document_id_idx ON applicability_rules (document_id);
CREATE INDEX IF NOT EXISTS dependency_chains_document_id_idx ON dependency_chains (document_id);
CREATE INDEX IF NOT EXISTS dependency_chains_start_node_id_idx ON dependency_chains (start_node_id);
CREATE INDEX IF NOT EXISTS concepts_public_concept_id_idx ON concepts (public_concept_id);
CREATE INDEX IF NOT EXISTS documents_supersedes_document_id_idx ON documents (supersedes_document_id);
