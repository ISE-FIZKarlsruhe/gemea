-- goethe_faust_ereignis_pairing_order: Goethe-Faust copy of ereignis_pairing_order.sql (root data/analysis_goethe_faust; run with --root data/analysis_goethe_faust).
-- ereignis_pairing_order: GeMeA draft 45 `Ereignis as event type` (gemea #54; GEMEA sprint-01 quality specs,
-- 2026-12-16). Does the i-th portal view event group belong to the i-th Event node of the record?
-- Root: reads the Parquet files directly (data/analysis), because the catalog views do not expose
--   file_row_number; the Goethe-Faust copy is goethe_faust_ereignis_pairing_order.sql (same text, other root).
--   Run from the gemea repo root with --root data/analysis.
-- Order: extract_statements.py writes one row group per flush, sorted with pyarrow sort_by, a stable sort
--   (pyarrow 21 docstring of sort_indices; tested), so rows with equal sort keys keep JSON order. All rows of a
--   record sit in one part file per partition. Hence, per obj_id:
--   Event position i = rank of the Event node's hasType row by file_row_number (edm.RDF.Event array order);
--   view group i = the i-th flex_mus_neu_100 "Ereignis" .content row; the flex_mus_neu_110 "wer" and
--   flex_mus_neu_130 "wann" rows after it (and before the next 100 row) belong to group i.
--   Checked on 23XJVF3IOKJAR2Y2ALXLDSWAIB2CZHRA (Goethe-Faust): VGZDHM5Z... then KHEX4AMM...,
--   Herstellung then Veröffentlichung, as in the JSON.
-- Records: paired (all Events hasType lido00003, Ereignis value count = events; as ereignis_paired_labels)
--   with >= 2 events and >= 2 distinct Ereignis values.
-- wer:  a wer value of group i matches a prefLabel of an Agent that is P11_had_participant of Event i, or the P11
--   row's own label. Both sides lower-case and trimmed; match = equal, or equal after removing every "(...)" and
--   turning "Last, First" into "First Last" (nrm), or equal first and last word of nrm when both have >= 2 words
--   (fl; catches middle names and initials).
-- wann: the first 4-digit year of a wann value of group i equals the first 4-digit year of the begin of a TimeSpan
--   that Event i occuredAt.
-- status per (record, position, dimension):
--   not_comparable   no value in group i, or Event i has no participant label / begin year;
--   match_same       matches Event i (match_same_also_other: it matches another Event of the record too);
--   match_other_only matches another Event of the record but not Event i (order mismatch);
--   no_match         matches no Event of the record.
-- Output per sector (+ All) x dimension: positions per status, and records whose comparable positions all
--   match_same (records_all_same) or that have >= 1 match_other_only (records_any_other_only).
WITH lido_csv AS (
    SELECT uri, notation, aliases FROM read_csv_auto('data/reference/lido-event-types.csv')
),
lido AS (
    SELECT uri, notation FROM lido_csv
    UNION ALL
    SELECT trim(unnest(string_split(aliases, '|'))), notation FROM lido_csv WHERE aliases IS NOT NULL
),
ev_rows AS MATERIALIZED (
    SELECT s.sector::VARCHAR AS sector, s.obj_id, s.node_uri, s.property, s.target_uri, s.label,
           s.file_row_number AS rn, l.notation
    FROM read_parquet('data/analysis_goethe_faust/statements/*/class=Event/*.parquet',
                      hive_partitioning = true, file_row_number = true) s
    LEFT JOIN lido l ON s.property = 'hasType' AND l.uri = replace(s.target_uri, 'https://', 'http://')
    WHERE s.property IN ('hasType', 'P11_had_participant', 'occuredAt')
),
ev AS (
    SELECT sector, obj_id, node_uri, min(rn) FILTER (WHERE property = 'hasType') AS type_rn,
           max(notation) AS notation
    FROM ev_rows GROUP BY sector, obj_id, node_uri
),
rec AS MATERIALIZED (
    SELECT sector, obj_id, count(*) AS n_events FROM ev GROUP BY sector, obj_id
    HAVING bool_and(coalesce(notation = 'lido00003', false))
),
ev_pos AS MATERIALIZED (
    SELECT e.obj_id, e.node_uri, row_number() OVER (PARTITION BY e.obj_id ORDER BY e.type_rn) AS pos
    FROM ev e SEMI JOIN rec r USING (obj_id)
),
vw AS MATERIALIZED (
    SELECT f.obj_id, f.field_key, trim(f.value) AS val,
           sum(CASE WHEN f.field_key = 'flex_mus_neu_100' THEN 1 ELSE 0 END)
               OVER (PARTITION BY f.obj_id ORDER BY f.filename, f.file_row_number) AS pos
    FROM read_parquet('data/analysis_goethe_faust/record_fields/*/block=view/*.parquet',
                      hive_partitioning = true, filename = true, file_row_number = true) f
    SEMI JOIN rec r USING (obj_id)
    WHERE f.field_key IN ('flex_mus_neu_100', 'flex_mus_neu_110', 'flex_mus_neu_130')
      AND f.json_path LIKE '%.content' AND nullif(trim(f.value), '') IS NOT NULL
),
paired AS MATERIALIZED (
    SELECT r.sector, r.obj_id, r.n_events
    FROM rec r JOIN vw v USING (obj_id)
    WHERE v.field_key = 'flex_mus_neu_100'
    GROUP BY r.sector, r.obj_id, r.n_events
    HAVING count(*) = r.n_events AND r.n_events >= 2 AND count(DISTINCT v.val) >= 2
),
positions AS (
    SELECT p.sector, p.obj_id, unnest(range(1, p.n_events + 1)) AS pos FROM paired p
),
-- participant labels per (record, event position)
p11 AS (
    SELECT e.obj_id, e.node_uri, e.target_uri, e.label
    FROM ev_rows e SEMI JOIN paired p USING (obj_id)
    WHERE e.property = 'P11_had_participant'
),
agent_lab AS (
    SELECT a.node_uri, a.label
    FROM read_parquet('data/analysis_goethe_faust/statements/*/class=Agent/*.parquet', hive_partitioning = true) a
    SEMI JOIN p11 USING (node_uri)
    WHERE a.property = 'prefLabel' AND a.label IS NOT NULL
),
ev_lab AS (
    SELECT DISTINCT x.obj_id, ep.pos, lower(trim(x.lab)) AS lab
    FROM (SELECT obj_id, node_uri, label AS lab FROM p11 WHERE label IS NOT NULL
          UNION ALL
          SELECT p.obj_id, p.node_uri, a.label FROM p11 p JOIN agent_lab a ON a.node_uri = p.target_uri) x
    JOIN ev_pos ep ON ep.obj_id = x.obj_id AND ep.node_uri = x.node_uri
),
-- begin years per (record, event position)
occ AS (
    SELECT e.obj_id, e.node_uri, e.target_uri
    FROM ev_rows e SEMI JOIN paired p USING (obj_id)
    WHERE e.property = 'occuredAt'
),
ts_begin AS (
    SELECT t.node_uri, regexp_extract(t.label, '(\d{4})', 1) AS yr
    FROM read_parquet('data/analysis_goethe_faust/statements/*/class=TimeSpan/*.parquet', hive_partitioning = true) t
    SEMI JOIN (SELECT target_uri AS node_uri FROM occ) o USING (node_uri)
    WHERE t.property = 'begin'
),
ev_year AS (
    SELECT DISTINCT o.obj_id, ep.pos, t.yr
    FROM occ o JOIN ts_begin t ON t.node_uri = o.target_uri
    JOIN ev_pos ep ON ep.obj_id = o.obj_id AND ep.node_uri = o.node_uri
    WHERE t.yr <> ''
),
-- view values per (record, group position), normalised for matching
wer AS (
    SELECT DISTINCT v.obj_id, v.pos, lower(v.val) AS w FROM vw v SEMI JOIN paired p USING (obj_id)
    WHERE v.field_key = 'flex_mus_neu_110' AND v.pos >= 1
),
wann AS (
    SELECT DISTINCT v.obj_id, v.pos, regexp_extract(v.val, '(\d{4})', 1) AS yr
    FROM vw v SEMI JOIN paired p USING (obj_id)
    WHERE v.field_key = 'flex_mus_neu_130' AND v.pos >= 1 AND regexp_extract(v.val, '(\d{4})', 1) <> ''
),
name_forms AS (
    SELECT DISTINCT s, n,
           CASE WHEN len(string_split(n, ' ')) >= 2
                THEN string_split(n, ' ')[1] || ' ' || string_split(n, ' ')[-1] END AS fl
    FROM (SELECT s, CASE WHEN length(n0) - length(replace(n0, ',', '')) = 1
                         THEN trim(split_part(n0, ',', 2)) || ' ' || trim(split_part(n0, ',', 1)) ELSE n0 END AS n
          FROM (SELECT s, trim(regexp_replace(regexp_replace(s, '\([^)]*\)', '', 'g'), '\s+', ' ', 'g')) AS n0
                FROM (SELECT w AS s FROM wer UNION SELECT lab FROM ev_lab)))
),
wer_hits AS (
    SELECT w.obj_id, w.pos AS vpos, l.pos AS epos
    FROM wer w JOIN name_forms fw ON fw.s = w.w
    JOIN ev_lab l ON l.obj_id = w.obj_id
    JOIN name_forms fl ON fl.s = l.lab
    WHERE w.w = l.lab OR (fw.n <> '' AND fw.n = fl.n) OR fw.fl = fl.fl
    GROUP BY ALL
),
wann_hits AS (
    SELECT w.obj_id, w.pos AS vpos, y.pos AS epos
    FROM wann w JOIN ev_year y ON y.obj_id = w.obj_id AND y.yr = w.yr
    GROUP BY ALL
),
status AS (
    SELECT dim, p.sector, p.obj_id, p.pos,
           CASE WHEN NOT has_val OR NOT has_ev THEN 'not_comparable'
                WHEN same AND other THEN 'match_same_also_other'
                WHEN same THEN 'match_same'
                WHEN other THEN 'match_other_only'
                ELSE 'no_match' END AS status
    FROM (
        SELECT 'wer' AS dim, p.sector, p.obj_id, p.pos,
               EXISTS (SELECT 1 FROM wer w WHERE w.obj_id = p.obj_id AND w.pos = p.pos) AS has_val,
               EXISTS (SELECT 1 FROM ev_lab l WHERE l.obj_id = p.obj_id AND l.pos = p.pos) AS has_ev,
               EXISTS (SELECT 1 FROM wer_hits h WHERE h.obj_id = p.obj_id AND h.vpos = p.pos AND h.epos = p.pos) AS same,
               EXISTS (SELECT 1 FROM wer_hits h WHERE h.obj_id = p.obj_id AND h.vpos = p.pos AND h.epos <> p.pos) AS other
        FROM positions p
        UNION ALL
        SELECT 'wann', p.sector, p.obj_id, p.pos,
               EXISTS (SELECT 1 FROM wann w WHERE w.obj_id = p.obj_id AND w.pos = p.pos),
               EXISTS (SELECT 1 FROM ev_year y WHERE y.obj_id = p.obj_id AND y.pos = p.pos),
               EXISTS (SELECT 1 FROM wann_hits h WHERE h.obj_id = p.obj_id AND h.vpos = p.pos AND h.epos = p.pos),
               EXISTS (SELECT 1 FROM wann_hits h WHERE h.obj_id = p.obj_id AND h.vpos = p.pos AND h.epos <> p.pos)
        FROM positions p
    ) p
),
per_rec AS (
    SELECT dim, sector, obj_id,
           count(*) FILTER (WHERE status <> 'not_comparable') AS n_comp,
           count(*) FILTER (WHERE status IN ('match_same', 'match_same_also_other')) AS n_same,
           count(*) FILTER (WHERE status = 'match_other_only') AS n_other
    FROM status GROUP BY dim, sector, obj_id
),
pos_agg AS (
    SELECT dim, sector,
           count(*) AS positions,
           count(*) FILTER (WHERE status = 'match_same') AS match_same,
           count(*) FILTER (WHERE status = 'match_same_also_other') AS match_same_also_other,
           count(*) FILTER (WHERE status = 'match_other_only') AS match_other_only,
           count(*) FILTER (WHERE status = 'no_match') AS no_match,
           count(*) FILTER (WHERE status = 'not_comparable') AS not_comparable
    FROM status GROUP BY GROUPING SETS ((dim, sector), (dim))
),
rec_agg AS (
    SELECT dim, sector,
           count(*) AS records,
           count(*) FILTER (WHERE n_comp > 0) AS records_comparable,
           count(*) FILTER (WHERE n_comp > 0 AND n_same = n_comp) AS records_all_same,
           count(*) FILTER (WHERE n_other > 0) AS records_any_other_only
    FROM per_rec GROUP BY GROUPING SETS ((dim, sector), (dim))
)
SELECT p.dim, p.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = p.sector), 'All') AS sector_label,
       r.records, r.records_comparable, r.records_all_same, r.records_any_other_only,
       p.positions, p.match_same, p.match_same_also_other, p.match_other_only, p.no_match, p.not_comparable
FROM pos_agg p JOIN rec_agg r ON r.dim = p.dim AND r.sector IS NOT DISTINCT FROM p.sector
ORDER BY p.dim, sector NULLS FIRST;
