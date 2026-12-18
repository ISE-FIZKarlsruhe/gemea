-- prov_d19_set_and_type: oracle counts for GeMeA draft 39 `graph/prov size` (gemea #42; D19 edm-set link and
-- dcterms:conformsTo / dcterms:type; GEMEA sprint-01 quality specs, 2026-12-16). Companion of prov_d19_record_fields.
-- Run with --root data/analysis (or data/analysis_goethe_faust).
-- Inputs: objects dataset_id, mapping_version, revision_id; record_fields block 'source'
--   source.description.record.href and source.description.record.type. empty = NULL or blank after trim.
-- iri = matches ^[A-Za-z][A-Za-z0-9+.-]*: (absolute IRI: scheme then colon).
-- part = 'records' (per sector + All):
--   records_with_set         dataset_id, mapping_version, revision_id all non-empty (CHO gets dcterms:isPartOf edm-set);
--   records_partial          1 or 2 of the three non-empty; split: mapping_no_revision, revision_no_mapping
--                            (whichever of the two is present without the other), and dataset_only (neither);
--   records_conforms_to      source href non-empty AND record type an absolute IRI;
--   records_type_not_iri     record type non-empty and not an absolute IRI;
--   datasets_type_not_iri    distinct dataset_id with >= 1 record whose type is non-empty and not an absolute IRI
--                            (All: dataset_id counted once over all sectors).
--   sets_full                distinct (dataset_id, mapping_version, revision_id) with all three non-empty (the edm-set
--                            nodes; prov_d19_record_fields.sets also counts (dataset, NULL, NULL));
--   datasets_with_set_full   distinct dataset_id with >= 1 full set; datasets_multi_full_set: > 1 full set
--                            (per sector; All counts each dataset_id once over all sectors);
--   sets_full_typed          distinct (dataset_id, source type with empty as its own value '(empty)', mapping_version,
--                            revision_id), the three non-empty (edm-set key with schema token, [PROV] Mocho D19
--                            amendment item 8); datasets_multi_full_set_typed: datasets with > 1 such key
--                            (per sector; All counts each dataset_id once over all sectors);
--   index_meta_records       records with type index.meta; index_meta_no_mapping_no_revision: of those, records
--                            with mapping_version and revision_id both empty.
-- part = 'type_not_iri': each non-IRI type value with records and datasets (per sector + All).
-- part = 'mixed_type_sets': full sets whose records have > 1 distinct source type (empty counted as the value
--   '(empty)'); value = the sorted type combination joined by ' + '; n_sets, n_records (per sector + All).
WITH fld AS MATERIALIZED (
    SELECT obj_id,
           max(CASE WHEN json_path = 'source.description.record.href' THEN nullif(trim(value), '') END) AS src_href,
           max(CASE WHEN json_path = 'source.description.record.type' THEN nullif(trim(value), '') END) AS src_type
    FROM record_fields
    WHERE block = 'source' AND json_path IN ('source.description.record.href', 'source.description.record.type')
    GROUP BY obj_id
),
obj AS MATERIALIZED (
    SELECT o.sector::VARCHAR AS sector, o.obj_id,
           nullif(trim(o.dataset_id), '') AS dataset_id,
           nullif(trim(o.mapping_version), '') AS mapping_version,
           nullif(trim(o.revision_id), '') AS revision_id,
           f.src_href, f.src_type,
           regexp_matches(f.src_type, '^[A-Za-z][A-Za-z0-9+.-]*:') AS type_is_iri
    FROM objects o LEFT JOIN fld f USING (obj_id)
),
flags AS (
    SELECT *,
           (dataset_id IS NOT NULL)::INT + (mapping_version IS NOT NULL)::INT + (revision_id IS NOT NULL)::INT AS n_set_fields
    FROM obj
),
rec AS (
    SELECT sector,
           count(*) AS records,
           count(*) FILTER (WHERE n_set_fields = 3) AS records_with_set,
           count(*) FILTER (WHERE n_set_fields IN (1, 2)) AS records_partial,
           count(*) FILTER (WHERE n_set_fields IN (1, 2) AND mapping_version IS NOT NULL AND revision_id IS NULL)
               AS partial_mapping_no_revision,
           count(*) FILTER (WHERE n_set_fields IN (1, 2) AND revision_id IS NOT NULL AND mapping_version IS NULL)
               AS partial_revision_no_mapping,
           count(*) FILTER (WHERE n_set_fields IN (1, 2) AND revision_id IS NULL AND mapping_version IS NULL)
               AS partial_dataset_only,
           count(*) FILTER (WHERE n_set_fields = 0) AS records_none_of_three,
           count(*) FILTER (WHERE src_href IS NOT NULL AND type_is_iri) AS records_conforms_to,
           count(*) FILTER (WHERE src_type IS NOT NULL AND NOT type_is_iri) AS records_type_not_iri,
           count(DISTINCT dataset_id) FILTER (WHERE src_type IS NOT NULL AND NOT type_is_iri) AS datasets_type_not_iri,
           count(*) FILTER (WHERE src_type = 'index.meta') AS index_meta_records,
           count(*) FILTER (WHERE src_type = 'index.meta' AND mapping_version IS NULL AND revision_id IS NULL)
               AS index_meta_no_mapping_no_revision
    FROM flags GROUP BY GROUPING SETS ((sector), ())
),
full_sets AS MATERIALIZED (
    SELECT sector, dataset_id, mapping_version, revision_id, count(*) AS n_records,
           list_sort(list_distinct(list(coalesce(src_type, '(empty)')))) AS types
    FROM obj WHERE dataset_id IS NOT NULL AND mapping_version IS NOT NULL AND revision_id IS NOT NULL
    GROUP BY sector, dataset_id, mapping_version, revision_id
),
full_ds AS (
    SELECT sector, dataset_id, count(DISTINCT (mapping_version, revision_id)) AS n_full_sets
    FROM full_sets GROUP BY GROUPING SETS ((sector, dataset_id), (dataset_id))
),
full_agg AS (
    SELECT f.sector,
           (SELECT count(DISTINCT (dataset_id, mapping_version, revision_id)) FROM full_sets x
            WHERE f.sector IS NULL OR x.sector = f.sector) AS sets_full,
           count(*) AS datasets_with_set_full,
           count(*) FILTER (WHERE n_full_sets > 1) AS datasets_multi_full_set
    FROM full_ds f GROUP BY f.sector
),
typed_sets AS MATERIALIZED (
    SELECT DISTINCT sector, dataset_id, coalesce(src_type, '(empty)') AS src_type, mapping_version, revision_id
    FROM obj WHERE dataset_id IS NOT NULL AND mapping_version IS NOT NULL AND revision_id IS NOT NULL
),
typed_ds AS (
    SELECT sector, dataset_id, count(DISTINCT (src_type, mapping_version, revision_id)) AS n_keys
    FROM typed_sets GROUP BY GROUPING SETS ((sector, dataset_id), (dataset_id))
),
typed_agg AS (
    SELECT t.sector,
           (SELECT count(DISTINCT (dataset_id, src_type, mapping_version, revision_id)) FROM typed_sets x
            WHERE t.sector IS NULL OR x.sector = t.sector) AS sets_full_typed,
           count(*) FILTER (WHERE n_keys > 1) AS datasets_multi_full_set_typed
    FROM typed_ds t GROUP BY t.sector
),
mixed AS (
    SELECT sector, array_to_string(types, ' + ') AS value, count(*) AS n_sets, sum(n_records) AS n_records
    FROM full_sets WHERE len(types) > 1
    GROUP BY GROUPING SETS ((sector, array_to_string(types, ' + ')), (array_to_string(types, ' + ')))
),
bad AS (
    SELECT sector, src_type AS value, count(*) AS n_records, count(DISTINCT dataset_id) AS n_datasets
    FROM obj WHERE src_type IS NOT NULL AND NOT type_is_iri
    GROUP BY GROUPING SETS ((sector, src_type), (src_type))
)
SELECT 'records' AS part, r.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = r.sector), 'All') AS sector_label,
       records, records_with_set, records_partial, partial_mapping_no_revision, partial_revision_no_mapping,
       partial_dataset_only, records_none_of_three, records_conforms_to, records_type_not_iri, datasets_type_not_iri,
       fa.sets_full, fa.datasets_with_set_full, fa.datasets_multi_full_set,
       ta.sets_full_typed, ta.datasets_multi_full_set_typed,
       index_meta_records, index_meta_no_mapping_no_revision,
       NULL AS value, NULL::BIGINT AS n_sets, NULL::BIGINT AS n_records, NULL::BIGINT AS n_datasets
FROM rec r LEFT JOIN full_agg fa ON fa.sector IS NOT DISTINCT FROM r.sector
LEFT JOIN typed_agg ta ON ta.sector IS NOT DISTINCT FROM r.sector
UNION ALL
SELECT 'type_not_iri', b.sector::BIGINT,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = b.sector), 'All'),
       NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
       value, NULL, n_records, n_datasets
FROM bad b
UNION ALL
SELECT 'mixed_type_sets', m.sector::BIGINT,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = m.sector), 'All'),
       NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
       value, n_sets, n_records, NULL
FROM mixed m
ORDER BY part, sector NULLS FIRST, n_records DESC NULLS LAST;
