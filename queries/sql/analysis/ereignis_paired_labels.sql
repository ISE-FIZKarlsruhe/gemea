-- ereignis_paired_labels: GeMeA draft 45 `Ereignis as event type` (gemea #54; GEMEA sprint-01 quality specs,
-- 2026-12-16), variant of ereignis_unknown_event_records restricted to paired records.
-- Run with --root data/analysis (or data/analysis_goethe_faust).
-- paired record = all Event nodes have hasType lido00003 "Unknown event" (concept URI or alias; https read as http;
--   data/reference/lido-event-types.csv) AND the number of portal view "Ereignis" values (record_fields block 'view',
--   field_key flex_mus_neu_100, .content leaves, trimmed, non-empty, repeats counted) equals the number of events.
-- part = 'records':  per sector (+ All): paired records, their Ereignis values, values that equal a LIDO label_de
--   exactly (after trim) and values that don't, paired records with >= 2 events, and of those the records with
--   >= 2 distinct values.
-- part = 'concepts': matching values per concept (notation, label_de), per sector (+ All): values and records.
-- part = 'nomatch':  top 20 non-matching values per sector (+ All) with values and records.
-- Order of the values against the Event nodes: see ereignis_pairing_order.sql (Parquet file_row_number).
WITH lido_csv AS (
    SELECT uri, notation, label_de, aliases FROM read_csv_auto('data/reference/lido-event-types.csv')
),
lido AS (
    SELECT uri, notation FROM lido_csv
    UNION ALL
    SELECT trim(unnest(string_split(aliases, '|'))), notation FROM lido_csv WHERE aliases IS NOT NULL
),
de_labels AS (
    SELECT trim(label_de) AS label_de, min(notation) AS notation FROM lido_csv GROUP BY 1
),
ev AS (
    SELECT s.sector::VARCHAR AS sector, s.obj_id, s.node_uri,
           max(l.notation) FILTER (WHERE s.property = 'hasType') AS notation
    FROM statements s
    LEFT JOIN lido l ON s.property = 'hasType' AND l.uri = replace(s.target_uri, 'https://', 'http://')
    WHERE s.class = 'Event'
    GROUP BY ALL
),
rec AS MATERIALIZED (
    SELECT sector, obj_id, count(*) AS n_events
    FROM ev GROUP BY sector, obj_id
    HAVING bool_and(coalesce(notation = 'lido00003', false))
),
vw AS MATERIALIZED (
    SELECT r.obj_id, trim(r.value) AS val
    FROM record_fields r SEMI JOIN rec u USING (obj_id)
    WHERE r.block = 'view' AND r.field_key = 'flex_mus_neu_100' AND r.json_path LIKE '%.content'
      AND nullif(trim(r.value), '') IS NOT NULL
),
paired AS MATERIALIZED (
    SELECT r.sector, r.obj_id, r.n_events, count(DISTINCT v.val) AS n_distinct
    FROM rec r JOIN vw v USING (obj_id)
    GROUP BY r.sector, r.obj_id, r.n_events
    HAVING count(*) = r.n_events
),
pv AS MATERIALIZED (
    SELECT p.sector, p.obj_id, v.val, d.notation, d.label_de
    FROM paired p JOIN vw v USING (obj_id) LEFT JOIN de_labels d ON d.label_de = v.val
),
records AS (
    SELECT p.sector,
           count(*) AS paired_records,
           sum(p.n_events) AS paired_values,
           sum(m.n_match) AS values_match_de,
           sum(p.n_events - m.n_match) AS values_no_match,
           count(*) FILTER (WHERE p.n_events >= 2) AS paired_multi_event,
           count(*) FILTER (WHERE p.n_events >= 2 AND p.n_distinct >= 2) AS paired_multi_event_multi_value
    FROM paired p
    JOIN (SELECT obj_id, count(notation) AS n_match FROM pv GROUP BY obj_id) m USING (obj_id)
    GROUP BY GROUPING SETS ((p.sector), ())
),
concepts AS (
    SELECT sector, notation, label_de, count(*) AS n_values, count(DISTINCT obj_id) AS n_records
    FROM pv WHERE notation IS NOT NULL
    GROUP BY GROUPING SETS ((sector, notation, label_de), (notation, label_de))
),
nomatch AS (
    SELECT sector, val, count(*) AS n_values, count(DISTINCT obj_id) AS n_records
    FROM pv WHERE notation IS NULL
    GROUP BY GROUPING SETS ((sector, val), (val))
    QUALIFY row_number() OVER (PARTITION BY sector ORDER BY count(*) DESC, val) <= 20
),
out AS (
    SELECT 'records' AS part, sector, paired_records, paired_values, values_match_de, values_no_match,
           paired_multi_event, paired_multi_event_multi_value,
           NULL AS concept, NULL AS value, NULL::BIGINT AS n_values, NULL::BIGINT AS n_records
    FROM records
    UNION ALL
    SELECT 'concepts', sector, NULL, NULL, NULL, NULL, NULL, NULL, notation, label_de, n_values, n_records
    FROM concepts
    UNION ALL
    SELECT 'nomatch', sector, NULL, NULL, NULL, NULL, NULL, NULL, NULL, val, n_values, n_records
    FROM nomatch
)
SELECT part, o.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = o.sector), 'All') AS sector_label,
       paired_records, paired_values, values_match_de, values_no_match,
       paired_multi_event, paired_multi_event_multi_value, concept, value, n_values, n_records
FROM out o
ORDER BY CASE part WHEN 'records' THEN 1 WHEN 'concepts' THEN 2 ELSE 3 END, sector NULLS FIRST,
         n_values DESC NULLS LAST, value;
