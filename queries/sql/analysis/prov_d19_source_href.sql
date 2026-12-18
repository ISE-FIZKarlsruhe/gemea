-- prov_d19_source_href: how records share their source record href, for GeMeA draft 39 `graph/prov size` (gemea #42;
-- GEMEA sprint-01 quality specs, 2026-12-16). Run with --root data/analysis (or data/analysis_goethe_faust).
-- Inputs: record_fields block 'source' source.description.record.href (trimmed, non-empty), block 'properties'
--   properties.item-id; objects dataset_id (trimmed, non-empty).
-- href form: /items/<item>/source/record; item part = the <item> segment (href_no_item_part: other forms).
-- part = 'records' (per sector + All; an href is counted in each sector where it occurs, All counts it once):
--   records_with_href, distinct_hrefs; shared_hrefs (> 1 record), records_on_shared_hrefs, max_records_per_href;
--   hrefs_multi_dataset (records carry > 1 distinct dataset_id); records_item_part_ne_item_id (item part present and
--   different from the record's item-id; expected = prov_d19_record_fields.ref_ne_item_id); href_no_item_part.
--   hrefs_multi_type_nonempty: hrefs whose records carry > 1 distinct non-empty source.description.record.type
--   (trimmed); hrefs_empty_plus_type: hrefs whose records carry exactly one non-empty type plus records with an
--   empty or missing type. Only hrefs with > 1 record can mix types, so only those are checked.
-- part = 'multi_dataset_examples': up to 10 hrefs per sector (+ All) with > 1 dataset_id: href, records, datasets,
--   the dataset_ids joined by ' | '.
WITH src AS MATERIALIZED (
    SELECT r.sector::VARCHAR AS sector, r.obj_id, trim(r.value) AS href,
           nullif(regexp_extract(trim(r.value), '^/items/([^/]+)/', 1), '') AS item_part
    FROM record_fields r
    WHERE r.block = 'source' AND r.json_path = 'source.description.record.href' AND nullif(trim(r.value), '') IS NOT NULL
),
items AS (
    SELECT obj_id, max(nullif(trim(value), '')) AS item_id
    FROM record_fields r SEMI JOIN src USING (obj_id)
    WHERE block = 'properties' AND json_path = 'properties.item-id'
    GROUP BY obj_id
),
rec AS MATERIALIZED (
    SELECT s.sector, s.obj_id, s.href, s.item_part, i.item_id, nullif(trim(o.dataset_id), '') AS dataset_id
    FROM src s LEFT JOIN items i USING (obj_id) LEFT JOIN objects o USING (obj_id)
),
per_href AS (
    SELECT sector, href, count(DISTINCT obj_id) AS n_records, count(DISTINCT dataset_id) AS n_datasets,
           string_agg(DISTINCT dataset_id, ' | ' ORDER BY dataset_id) AS datasets
    FROM rec GROUP BY GROUPING SETS ((sector, href), (href))
),
shared AS MATERIALIZED (
    SELECT href FROM src GROUP BY href HAVING count(*) > 1
),
shared_rec AS MATERIALIZED (
    SELECT s.sector, s.obj_id, s.href FROM src s SEMI JOIN shared USING (href)
),
shared_types AS (
    SELECT r.obj_id, max(nullif(trim(r.value), '')) AS src_type
    FROM record_fields r SEMI JOIN shared_rec USING (obj_id)
    WHERE r.block = 'source' AND r.json_path = 'source.description.record.type'
    GROUP BY r.obj_id
),
type_mix AS (
    SELECT s.sector, s.href, count(DISTINCT t.src_type) AS n_types, bool_or(t.src_type IS NULL) AS has_empty_type
    FROM shared_rec s LEFT JOIN shared_types t USING (obj_id)
    GROUP BY GROUPING SETS ((s.sector, s.href), (s.href))
),
type_agg AS (
    SELECT sector, count(*) FILTER (WHERE n_types > 1) AS hrefs_multi_type_nonempty,
           count(*) FILTER (WHERE n_types = 1 AND has_empty_type) AS hrefs_empty_plus_type
    FROM type_mix GROUP BY sector
),
href_agg AS (
    SELECT sector, count(*) AS distinct_hrefs,
           count(*) FILTER (WHERE n_records > 1) AS shared_hrefs,
           sum(n_records) FILTER (WHERE n_records > 1) AS records_on_shared_hrefs,
           max(n_records) AS max_records_per_href,
           count(*) FILTER (WHERE n_datasets > 1) AS hrefs_multi_dataset
    FROM per_href GROUP BY sector
),
rec_agg AS (
    SELECT sector, count(DISTINCT obj_id) AS records_with_href,
           count(DISTINCT obj_id) FILTER (WHERE item_part IS NOT NULL AND item_part IS DISTINCT FROM item_id)
               AS records_item_part_ne_item_id,
           count(DISTINCT obj_id) FILTER (WHERE item_part IS NULL) AS href_no_item_part
    FROM rec GROUP BY GROUPING SETS ((sector), ())
),
examples AS (
    SELECT sector, href, n_records, n_datasets, datasets
    FROM per_href WHERE n_datasets > 1
    QUALIFY row_number() OVER (PARTITION BY sector ORDER BY n_records DESC, href) <= 10
)
SELECT 'records' AS part, r.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = r.sector), 'All') AS sector_label,
       r.records_with_href, h.distinct_hrefs, h.shared_hrefs, h.records_on_shared_hrefs, h.max_records_per_href,
       h.hrefs_multi_dataset, r.records_item_part_ne_item_id, r.href_no_item_part,
       coalesce(t.hrefs_multi_type_nonempty, 0) AS hrefs_multi_type_nonempty,
       coalesce(t.hrefs_empty_plus_type, 0) AS hrefs_empty_plus_type,
       NULL AS href, NULL::BIGINT AS n_records, NULL::BIGINT AS n_datasets, NULL AS datasets
FROM rec_agg r LEFT JOIN href_agg h ON h.sector IS NOT DISTINCT FROM r.sector
LEFT JOIN type_agg t ON t.sector IS NOT DISTINCT FROM r.sector
UNION ALL
SELECT 'multi_dataset_examples', e.sector::BIGINT,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = e.sector), 'All'),
       NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, e.href, e.n_records, e.n_datasets, e.datasets
FROM examples e
ORDER BY part DESC, sector NULLS FIRST, n_records DESC NULLS LAST;
