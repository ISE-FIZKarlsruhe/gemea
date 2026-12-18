-- ereignis_unknown_event_records: precondition check for GeMeA draft 45 `Ereignis as event type` (gemea #54;
-- GEMEA sprint-01 quality specs, 2026-12-16). Run with --root data/analysis (or data/analysis_goethe_faust).
-- Records whose Event nodes all have hasType lido00003 "Unknown event" / "Unbekanntes Ereignis" (concept URI or its
-- alias eventType/unspecified_event; https read as http; data/reference/lido-event-types.csv): do they carry as many
-- portal view "Ereignis" values (record_fields block 'view', field_key flex_mus_neu_100, .content leaves; repeated
-- values counted) as events, and what do those values say?
-- events = distinct Event node_uri of the record; an Event without a hasType, or with any other type, excludes the record.
-- part = 'records': per sector (+ All): records with events, records with all events lido00003 (all_unknown), and of
--   those: view values = events, more, fewer (incl. none).
-- part = 'labels':  the Ereignis view values of all_unknown records, per sector (+ All): label_class = lido00003_de
--   (exact "Unbekanntes Ereignis"), other_lido_de (exact German label of another LIDO concept; concept in detail),
--   lido_en (exact English label of any concept), other; top 20 values per sector x class with counts.
WITH lido AS (
    SELECT uri, notation, label_en, label_de FROM read_csv_auto('data/reference/lido-event-types.csv')
    UNION ALL
    SELECT trim(unnest(string_split(aliases, '|'))), notation, label_en, label_de
    FROM read_csv_auto('data/reference/lido-event-types.csv') WHERE aliases IS NOT NULL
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
    SELECT sector, obj_id, count(*) AS n_events,
           bool_and(coalesce(notation = 'lido00003', false)) AS all_unknown
    FROM ev GROUP BY sector, obj_id
),
vw AS MATERIALIZED (
    SELECT r.obj_id, trim(r.value) AS val
    FROM record_fields r SEMI JOIN (SELECT obj_id FROM rec WHERE all_unknown) u USING (obj_id)
    WHERE r.block = 'view' AND r.field_key = 'flex_mus_neu_100' AND r.json_path LIKE '%.content'
      AND nullif(trim(r.value), '') IS NOT NULL
),
vcount AS (SELECT obj_id, count(*) AS n_view FROM vw GROUP BY obj_id),
records AS (
    SELECT 'records' AS part, r.sector,
           count(*) AS records_with_events,
           count(*) FILTER (WHERE all_unknown) AS records_all_unknown,
           count(*) FILTER (WHERE all_unknown AND coalesce(v.n_view, 0) = n_events) AS view_eq_events,
           count(*) FILTER (WHERE all_unknown AND coalesce(v.n_view, 0) > n_events) AS view_more,
           count(*) FILTER (WHERE all_unknown AND coalesce(v.n_view, 0) < n_events) AS view_fewer,
           count(*) FILTER (WHERE all_unknown AND v.n_view IS NULL) AS view_none,
           sum(n_events) FILTER (WHERE all_unknown) AS events_all_unknown
    FROM rec r LEFT JOIN vcount v USING (obj_id)
    GROUP BY GROUPING SETS ((r.sector), ())
),
lab AS (
    SELECT r.sector, v.val,
           CASE WHEN v.val = (SELECT label_de FROM lido WHERE notation = 'lido00003' LIMIT 1) THEN 'lido00003_de'
                WHEN v.val IN (SELECT label_de FROM lido) THEN 'other_lido_de'
                WHEN v.val IN (SELECT label_en FROM lido) THEN 'lido_en'
                ELSE 'other' END AS label_class
    FROM vw v JOIN rec r USING (obj_id)
),
lab_agg AS (
    SELECT sector, label_class, val, count(*) AS n
    FROM lab GROUP BY GROUPING SETS ((sector, label_class, val), (label_class, val))
),
lab_cls AS (
    SELECT sector, label_class, count(*) AS n FROM lab GROUP BY GROUPING SETS ((sector, label_class), (label_class))
),
labels AS (
    SELECT 'labels' AS part, a.sector, a.label_class, a.val, a.n,
           round(100.0 * a.n / sum(a.n) OVER (PARTITION BY a.sector), 3) AS pct_of_sector_values,
           c.n AS class_total,
           (SELECT min(notation) FROM lido WHERE label_de = a.val) AS concept
    FROM lab_agg a JOIN lab_cls c ON c.sector IS NOT DISTINCT FROM a.sector AND c.label_class = a.label_class
    QUALIFY row_number() OVER (PARTITION BY a.sector, a.label_class ORDER BY a.n DESC, a.val) <= 20
)
SELECT part, r.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = r.sector), 'All') AS sector_label,
       records_with_events, records_all_unknown, view_eq_events, view_more, view_fewer, view_none, events_all_unknown,
       NULL AS label_class, NULL AS value, NULL::BIGINT AS n_values, NULL::DOUBLE AS pct_of_sector_values,
       NULL::BIGINT AS class_total, NULL AS concept
FROM records r
UNION ALL
SELECT part, sector::BIGINT,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = b.sector), 'All'),
       NULL, NULL, NULL, NULL, NULL, NULL, NULL, label_class, val, n, pct_of_sector_values, class_total, concept
FROM labels b
ORDER BY part DESC, sector NULLS FIRST, label_class, n_values DESC NULLS LAST;
