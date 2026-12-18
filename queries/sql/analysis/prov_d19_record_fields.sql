-- prov_d19_record_fields: counts for GeMeA draft 39 `graph/prov size` (gemea #42; D19 items 1-4 and the edm-set node;
-- GEMEA sprint-01 quality specs, 2026-12-16). Run with --root data/analysis (or data/analysis_goethe_faust).
-- Inputs: objects (dataset_id, mapping_version, revision_id, ingest_date, source_record_type);
--   record_fields block 'properties' properties.item-id; block 'source' source.description.record.href / .ref.
-- empty = NULL or blank after trim. Binary entries are not in the Parquet (no binaries block), so (f) is not here.
-- part = 'records' (per sector + All):
--   (a) sets = distinct (dataset_id, mapping_version, revision_id) with a dataset_id (All: distinct over sectors);
--       datasets; datasets_multi_set = datasets with > 1 set (dataset counted per sector, as in
--       prov_dataset_constant_fields; All counts each dataset_id once over all sectors); datasets_no_mapping =
--       datasets whose mapping_version is empty on every record (prov_dataset_constant_fields' "not one mapping"
--       = datasets_multi_set by mapping + datasets_no_mapping);
--   (b) records with an empty field, one column each;
--   (c) source record ref vs properties.item-id: equal / different / ref empty (item-id empty counted apart);
--   (d) records whose source_record_type is outside the D19 list (empty is in the list).
-- part = 'srctype_outside': each source_record_type outside the list, with records (per sector + All).
-- part = 'unsafe': (e) mapping_version / revision_id values with a character that is not safe in a URN segment
--   (whitespace, ':', '/', '#', '%', '?', '[', ']', '@', '<', '>', '"', '{', '}', '|', '\', '^', '`', non-ASCII):
--   per field, the distinct unsafe values and their records (All only; top 20 values per field).
WITH src_types(t) AS (
    VALUES ('http://www.lido-schema.org/'), ('http://www.loc.gov/METS/'), ('http://www.loc.gov/MARC21/slim/'),
           ('urn:isbn:1-931666-22-9'), ('http://purl.org/dc/elements/1.1/'), ('http://www.europeana.eu/schemas/edm/'),
           ('http://www.filmstandards.org/schemas/OAI/2.0/oai_dif/'), ('http://www.rjm.de/denkxweb/denkxml/'),
           ('index.meta')
),
fld AS MATERIALIZED (
    SELECT obj_id,
           max(CASE WHEN json_path = 'properties.item-id' THEN nullif(trim(value), '') END) AS item_id,
           max(CASE WHEN json_path = 'source.description.record.href' THEN nullif(trim(value), '') END) AS src_href,
           max(CASE WHEN json_path = 'source.description.record.ref' THEN nullif(trim(value), '') END) AS src_ref
    FROM record_fields
    WHERE (block = 'properties' AND json_path = 'properties.item-id')
       OR (block = 'source' AND json_path IN ('source.description.record.href', 'source.description.record.ref'))
    GROUP BY obj_id
),
obj AS MATERIALIZED (
    SELECT o.sector::VARCHAR AS sector, o.obj_id,
           nullif(trim(o.dataset_id), '') AS dataset_id,
           nullif(trim(o.mapping_version), '') AS mapping_version,
           nullif(trim(o.revision_id), '') AS revision_id,
           nullif(trim(o.ingest_date), '') AS ingest_date,
           nullif(trim(o.source_record_type), '') AS source_record_type,
           f.item_id, f.src_href, f.src_ref
    FROM objects o LEFT JOIN fld f USING (obj_id)
),
ds AS (
    SELECT sector, dataset_id, count(DISTINCT (mapping_version, revision_id)) AS n_sets,
           count(mapping_version) AS n_mapping_filled
    FROM obj WHERE dataset_id IS NOT NULL GROUP BY GROUPING SETS ((sector, dataset_id), (dataset_id))
),
ds_agg AS (
    SELECT sector, count(*) AS datasets, count(*) FILTER (WHERE n_sets > 1) AS datasets_multi_set,
           count(*) FILTER (WHERE n_mapping_filled = 0) AS datasets_no_mapping
    FROM ds GROUP BY sector
),
rec_agg AS (
    SELECT sector,
           count(*) AS records,
           count(DISTINCT (dataset_id, mapping_version, revision_id)) FILTER (WHERE dataset_id IS NOT NULL) AS sets,
           count(*) FILTER (WHERE dataset_id IS NULL) AS empty_dataset_id,
           count(*) FILTER (WHERE mapping_version IS NULL) AS empty_mapping_version,
           count(*) FILTER (WHERE revision_id IS NULL) AS empty_revision_id,
           count(*) FILTER (WHERE ingest_date IS NULL) AS empty_ingest_date,
           count(*) FILTER (WHERE source_record_type IS NULL) AS empty_source_record_type,
           count(*) FILTER (WHERE src_href IS NULL) AS empty_source_href,
           count(*) FILTER (WHERE src_ref IS NULL) AS empty_source_ref,
           count(*) FILTER (WHERE item_id IS NULL) AS empty_item_id,
           count(*) FILTER (WHERE src_ref IS NOT NULL AND src_ref = item_id) AS ref_eq_item_id,
           count(*) FILTER (WHERE src_ref IS NOT NULL AND src_ref IS DISTINCT FROM item_id) AS ref_ne_item_id,
           count(*) FILTER (WHERE src_ref IS NOT NULL AND src_ref = obj_id) AS ref_eq_obj_id,
           count(*) FILTER (WHERE source_record_type IS NOT NULL
                              AND source_record_type NOT IN (SELECT t FROM src_types)) AS srctype_outside_list
    FROM obj GROUP BY GROUPING SETS ((sector), ())
),
srctype AS (
    SELECT sector, source_record_type AS value, count(*) AS n_records
    FROM obj
    WHERE source_record_type IS NOT NULL AND source_record_type NOT IN (SELECT t FROM src_types)
    GROUP BY GROUPING SETS ((sector, source_record_type), (source_record_type))
),
unsafe_vals AS (
    SELECT 'mapping_version' AS field, mapping_version AS value, count(*) AS n_records
    FROM obj WHERE regexp_matches(mapping_version, '[[:space:]:/#%?\[\]@<>"{}|\\^`]|[^\x00-\x7F]') GROUP BY 2
    UNION ALL
    SELECT 'revision_id', revision_id, count(*)
    FROM obj WHERE regexp_matches(revision_id, '[[:space:]:/#%?\[\]@<>"{}|\\^`]|[^\x00-\x7F]') GROUP BY 2
),
unsafe AS (
    SELECT field, value, n_records,
           count(*) OVER (PARTITION BY field) AS distinct_unsafe_values,
           sum(n_records) OVER (PARTITION BY field) AS records_unsafe
    FROM unsafe_vals
    QUALIFY row_number() OVER (PARTITION BY field ORDER BY n_records DESC, value) <= 20
)
SELECT 'records' AS part, r.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = r.sector), 'All') AS sector_label,
       r.records, r.sets, d.datasets, d.datasets_multi_set, d.datasets_no_mapping,
       r.empty_dataset_id, r.empty_mapping_version, r.empty_revision_id, r.empty_ingest_date,
       r.empty_source_record_type, r.empty_source_href, r.empty_source_ref, r.empty_item_id,
       r.ref_eq_item_id, r.ref_ne_item_id, r.ref_eq_obj_id, r.srctype_outside_list,
       NULL AS field, NULL AS value, NULL::BIGINT AS n_records,
       NULL::BIGINT AS distinct_unsafe_values, NULL::BIGINT AS records_unsafe
FROM rec_agg r LEFT JOIN ds_agg d ON d.sector IS NOT DISTINCT FROM r.sector
UNION ALL
SELECT 'srctype_outside', s.sector::BIGINT,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = s.sector), 'All'),
       NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
       'source_record_type', s.value, s.n_records, NULL, NULL
FROM srctype s
UNION ALL
SELECT 'unsafe', NULL, 'All', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
       NULL, NULL, u.field, u.value, u.n_records, u.distinct_unsafe_values, u.records_unsafe
FROM unsafe u
ORDER BY part, sector NULLS FIRST, field, n_records DESC NULLS LAST;
