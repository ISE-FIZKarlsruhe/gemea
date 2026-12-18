-- prov_d18_dataset_schema: does each dataset have one schema (source record type) and one sector? For [PROV] Mocho's
-- check of D18 decision 2 "one schema per dataset", via GeMeA draft 39 `graph/prov size` (gemea #42; GEMEA sprint-01
-- quality specs, 2026-12-16). Run with --root data/analysis (or data/analysis_goethe_faust).
-- Inputs: objects dataset_id (trimmed, non-empty), sector; record_fields block 'source' source.description.record.type
--   (trimmed; empty values are left out of the type counts).
-- Datasets are taken over all sectors (one dataset_id = one dataset).
-- iri_ok = matches ^[A-Za-z][A-Za-z0-9+.-]*: and contains no whitespace, < > " { } | \ ^ `.
-- part = 'summary' (one row): datasets; multi_type_datasets / _records (> 1 distinct non-empty type);
--   multi_type_iri_datasets / _records (> 1 distinct non-empty iri_ok type); multi_sector_datasets / _records.
-- part = 'type_combo':     per type combination (sorted, ' + '): datasets, records, example dataset_id (min).
-- part = 'type_combo_iri': the same with iri_ok types only.
-- part = 'sector_combo':   per sector combination (sorted codes, ' + '): datasets, records, example dataset_id.
WITH typ AS (
    SELECT obj_id, max(nullif(trim(value), '')) AS src_type
    FROM record_fields
    WHERE block = 'source' AND json_path = 'source.description.record.type'
    GROUP BY obj_id
),
obj AS MATERIALIZED (
    SELECT o.sector::VARCHAR AS sector, nullif(trim(o.dataset_id), '') AS dataset_id, t.src_type,
           t.src_type IS NOT NULL AND regexp_matches(t.src_type, '^[A-Za-z][A-Za-z0-9+.-]*:')
               AND NOT regexp_matches(t.src_type, '[[:space:]<>"{}|\\^`]') AS iri_ok
    FROM objects o LEFT JOIN typ t USING (obj_id)
    WHERE nullif(trim(o.dataset_id), '') IS NOT NULL
),
ds AS MATERIALIZED (
    SELECT dataset_id, count(*) AS n_records,
           list_sort(list_distinct(list(src_type) FILTER (WHERE src_type IS NOT NULL))) AS types,
           list_sort(list_distinct(list(src_type) FILTER (WHERE iri_ok))) AS types_iri,
           list_sort(list_distinct(list(sector))) AS sectors
    FROM obj GROUP BY dataset_id
),
summary_row AS (
    SELECT count(*) AS datasets,
           count(*) FILTER (WHERE len(types) > 1) AS multi_type_datasets,
           coalesce(sum(n_records) FILTER (WHERE len(types) > 1), 0) AS multi_type_records,
           count(*) FILTER (WHERE len(types_iri) > 1) AS multi_type_iri_datasets,
           coalesce(sum(n_records) FILTER (WHERE len(types_iri) > 1), 0) AS multi_type_iri_records,
           count(*) FILTER (WHERE len(sectors) > 1) AS multi_sector_datasets,
           coalesce(sum(n_records) FILTER (WHERE len(sectors) > 1), 0) AS multi_sector_records
    FROM ds
),
combos AS (
    SELECT 'type_combo' AS part, array_to_string(types, ' + ') AS combo, count(*) AS n_datasets,
           sum(n_records) AS n_records, min(dataset_id) AS example_dataset_id
    FROM ds WHERE len(types) > 1 GROUP BY 2
    UNION ALL
    SELECT 'type_combo_iri', array_to_string(types_iri, ' + '), count(*), sum(n_records), min(dataset_id)
    FROM ds WHERE len(types_iri) > 1 GROUP BY 2
    UNION ALL
    SELECT 'sector_combo', array_to_string(sectors, ' + '), count(*), sum(n_records), min(dataset_id)
    FROM ds WHERE len(sectors) > 1 GROUP BY 2
)
SELECT 'summary' AS part, datasets, multi_type_datasets, multi_type_records, multi_type_iri_datasets,
       multi_type_iri_records, multi_sector_datasets, multi_sector_records,
       NULL AS combo, NULL::BIGINT AS n_datasets, NULL::BIGINT AS n_records, NULL AS example_dataset_id
FROM summary_row
UNION ALL
SELECT part, NULL, NULL, NULL, NULL, NULL, NULL, NULL, combo, n_datasets, n_records, example_dataset_id
FROM combos
ORDER BY part DESC, n_datasets DESC NULLS FIRST, combo;
