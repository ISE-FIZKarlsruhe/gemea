-- index_day_count_in_rdf: do the CORTEX-24 day-count index dates (view fields begin_time, end_time) occur in the
-- DDB-EDM RDF part of the records (statements, json_path edm.RDF.*), or only in the view/index block?
-- Per sector and in total (sector 0):
--   n_records_view_daycount      records with view begin_time or end_time (= CORTEX-24, index_day_count_dates.sql)
--   n_rdf_time_keys              RDF statements whose key or JSON path names begin_time / end_time / *_time
--   n_records_rdf_same_value     records where an RDF label or target equals one of the record's day counts,
--                                value 0 excluded
--   n_records_rdf_same_value_0   the same for the value 0 only (TimeSpan year 0 next to day count 0, coincidence)
-- Run with --root data/analysis (or the
-- Goethe-Faust layer).
WITH
v AS (
    SELECT DISTINCT sector::INTEGER AS sector, obj_id, value FROM record_fields
    WHERE block = 'view' AND field_key IN ('begin_time', 'end_time') AND value IS NOT NULL
),
view_rec AS (
    SELECT sector, count(DISTINCT obj_id) AS n FROM v GROUP BY sector
    UNION ALL SELECT 0, count(DISTINCT obj_id) FROM v
),
keys AS (
    SELECT sector::INTEGER AS sector, count(*) AS n FROM statements
    WHERE property ILIKE '%_time' OR json_path ILIKE '%begin_time%' OR json_path ILIKE '%end_time%'
    GROUP BY sector
),
keys_all AS (
    SELECT sector, n FROM keys UNION ALL SELECT 0, coalesce(sum(n), 0) FROM keys
),
-- day counts are whole numbers, so only RDF values made of digits can match; this keeps the join small
rdf_digits AS (
    SELECT DISTINCT obj_id, label AS value FROM statements WHERE regexp_full_match(label, '-?\d+')
    UNION
    SELECT DISTINCT obj_id, target_uri FROM statements WHERE regexp_full_match(target_uri, '-?\d+')
),
same AS (
    SELECT v.sector, v.obj_id, bool_or(v.value <> '0') AS nonzero, bool_or(v.value = '0') AS zero
    FROM v JOIN rdf_digits d ON d.obj_id = v.obj_id AND d.value = v.value
    GROUP BY ALL
),
same_all AS (
    SELECT sector, count(*) FILTER (WHERE nonzero) AS n_nonzero, count(*) FILTER (WHERE zero) AS n_zero
    FROM same GROUP BY sector
    UNION ALL
    SELECT 0, count(*) FILTER (WHERE nonzero), count(*) FILTER (WHERE zero) FROM same
),
sectors AS (
    SELECT DISTINCT sector::INTEGER AS sector FROM objects UNION ALL SELECT 0
)
SELECT s.sector, coalesce(l.sector_label, 'All sectors') AS sector_label,
       coalesce(r.n, 0) AS n_records_view_daycount, coalesce(k.n, 0) AS n_rdf_time_keys,
       coalesce(m.n_nonzero, 0) AS n_records_rdf_same_value, coalesce(m.n_zero, 0) AS n_records_rdf_same_value_0
FROM sectors s
LEFT JOIN view_rec r USING (sector)
LEFT JOIN keys_all k USING (sector)
LEFT JOIN same_all m USING (sector)
LEFT JOIN sector_labels l USING (sector)
ORDER BY s.sector
