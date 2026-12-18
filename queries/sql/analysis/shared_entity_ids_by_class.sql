-- shared_entity_ids_by_class: combined CSV of the per-class shared-entity-ID queries for GeMeA draft 11 `shared
-- entity ids` (gemea #15) and `DDBEDM-28 entity IDs shared across records` (TD-052). Since 2026-12-16 the work is
-- split: shared_entity_ids_{agent,place,concept,timespan}.sql (one class each; the four-class version ran out of disk
-- at 86 GiB of spill) and shared_entity_ids_cross_class.sql. Run those first, with the same --root and date; this
-- query only stacks their CSVs (columns, groups and rules: see shared_entity_ids_agent.sql).
-- Run with --root data/analysis; for Goethe-Faust replace data/processed/analysis/ by data/processed/analysis_goethe_faust/.
-- Inputs are the 2026-12-16 runs (date fixed below).
SELECT * FROM read_csv_auto([
    'data/processed/analysis/shared_entity_ids_agent_20261216.csv',
    'data/processed/analysis/shared_entity_ids_concept_20261216.csv',
    'data/processed/analysis/shared_entity_ids_place_20261216.csv',
    'data/processed/analysis/shared_entity_ids_timespan_20261216.csv'], union_by_name = true, all_varchar = true)
UNION ALL BY NAME
SELECT part, class, id_form, ids AS shared_ids, example_id AS node_uri
FROM read_csv_auto('data/processed/analysis/shared_entity_ids_cross_class_20261216.csv', all_varchar = true)
ORDER BY part DESC, class, sector NULLS FIRST, id_form;
