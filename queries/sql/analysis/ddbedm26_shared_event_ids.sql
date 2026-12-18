-- ddbedm26_shared_event_ids: baseline for `DDBEDM-26 event IDs shared across records` (quality structural inventory)
-- before graph/ddbedm is reloaded with record-scoped event IRIs (cls-D53 amendment) ([TGDK] MOCHO Iterative KG
-- also cited by GeMeA draft 08 `Event duplicated across records` (gemea #12),
-- which asked for the type signature (2026-12-16). Run with --root data/analysis or data/analysis_goethe_faust.
-- event = (obj_id, node_uri) with class 'Event'; event ID = node_uri. Shared = one ID used by more than one record.
-- Rewritten 2026-12-16: the first version (string signatures) ran over 7 h; 149,262 shared IDs carry 23.0 M events
-- (one ID: 1.5 M records). Signatures are now 64-bit hashes of the sorted distinct values (0 = none stated).
-- Counts-only cut 2026-12-16: the hash rewrite still ran over 10 h on the full
-- corpus. Signature = bit_xor of the hashes of the distinct values (order-free, no lists); "more than one signature"
-- = min <> max (no count(DISTINCT)). part = 'large_ids' lists IDs with > 10,000 records on their own.
-- Per record, each shared ID gets four signatures:
--   place        happenedAt: target_uri for node_ext (GND etc.), lower-cased label for node_int
--   date         occuredAt: TimeSpan begin/end of the record's own TimeSpan node; target_uri for dangling_id/node_ext
--   participant  P11_had_participant: as place
--   type         hasType: target_uri (LIDO event type)
-- disagree_*        = the ID's records carry more than one signature, a record without the attribute included
--                     (the KG then gives every record the union, e.g. Leipzig in e1_shared_event_example)
-- disagree_*_stated = same, but only among records that state the attribute (two or more different stated values)
-- Sector rows count IDs within the sector; the All row counts over all sectors (an ID may span sectors:
-- shared_ids_cross_sector).
WITH ev AS MATERIALIZED (
    SELECT DISTINCT sector, obj_id, node_uri FROM statements WHERE class = 'Event'
),
ids AS MATERIALIZED (
    SELECT node_uri, count(*) AS n_rec, count(DISTINCT sector) AS n_sec FROM ev GROUP BY node_uri
),
sh AS MATERIALIZED (
    SELECT ev.* FROM ev SEMI JOIN (SELECT node_uri FROM ids WHERE n_rec > 1) x USING (node_uri)
),
st AS MATERIALIZED (
    SELECT s.obj_id, s.node_uri, s.property, s.value_kind, s.target_uri, s.label
    FROM statements s SEMI JOIN sh USING (obj_id, node_uri)
    WHERE s.class = 'Event' AND s.property IN ('happenedAt', 'occuredAt', 'P11_had_participant', 'hasType')
),
ts AS (
    SELECT t.obj_id, t.node_uri AS ts_uri,
           coalesce(max(t.label) FILTER (WHERE t.property = 'begin'), '') || '/' ||
           coalesce(max(t.label) FILTER (WHERE t.property = 'end'), '') AS k
    FROM statements t
    SEMI JOIN (SELECT obj_id, target_uri AS node_uri FROM st WHERE property = 'occuredAt' AND value_kind = 'node_int') x
         USING (obj_id, node_uri)
    WHERE t.class = 'TimeSpan' GROUP BY t.obj_id, t.node_uri
),
vals AS (
    SELECT st.obj_id, st.node_uri, st.property,
           CASE WHEN st.property = 'occuredAt' AND st.value_kind = 'node_int' THEN ts.k
                WHEN st.property <> 'hasType' AND st.value_kind = 'node_int' THEN lower(trim(st.label))
                ELSE coalesce(st.target_uri, lower(trim(st.label))) END AS k
    FROM st LEFT JOIN ts ON ts.obj_id = st.obj_id AND ts.ts_uri = st.target_uri AND st.property = 'occuredAt'
),
prop_sig AS (
    SELECT obj_id, node_uri, property, bit_xor(hash(k)) | 1 AS h
    FROM (SELECT DISTINCT obj_id, node_uri, property, k FROM vals WHERE k IS NOT NULL)
    GROUP BY obj_id, node_uri, property
),
sig AS MATERIALIZED (
    SELECT sh.sector, sh.obj_id, sh.node_uri,
           coalesce(max(p.h) FILTER (WHERE p.property = 'happenedAt'), 0) AS s_place,
           coalesce(max(p.h) FILTER (WHERE p.property = 'occuredAt'), 0) AS s_date,
           coalesce(max(p.h) FILTER (WHERE p.property = 'P11_had_participant'), 0) AS s_part,
           coalesce(max(p.h) FILTER (WHERE p.property = 'hasType'), 0) AS s_type
    FROM sh LEFT JOIN prop_sig p USING (obj_id, node_uri)
    GROUP BY sh.sector, sh.obj_id, sh.node_uri
),
per_id_sec AS (
    SELECT sector, node_uri, count(*) AS n_rec,
           1 + (min(s_place) <> max(s_place))::INT AS dp, 1 + coalesce(min(nullif(s_place, 0)) <> max(nullif(s_place, 0)), false)::INT AS dps,
           1 + (min(s_date) <> max(s_date))::INT AS dd, 1 + coalesce(min(nullif(s_date, 0)) <> max(nullif(s_date, 0)), false)::INT AS dds,
           1 + (min(s_part) <> max(s_part))::INT AS dq, 1 + coalesce(min(nullif(s_part, 0)) <> max(nullif(s_part, 0)), false)::INT AS dqs,
           1 + (min(s_type) <> max(s_type))::INT AS dt, 1 + coalesce(min(nullif(s_type, 0)) <> max(nullif(s_type, 0)), false)::INT AS dts
    FROM sig GROUP BY sector, node_uri
),
per_id_all AS MATERIALIZED (
    SELECT node_uri, count(*) AS n_rec,
           1 + (min(s_place) <> max(s_place))::INT AS dp, 1 + coalesce(min(nullif(s_place, 0)) <> max(nullif(s_place, 0)), false)::INT AS dps,
           1 + (min(s_date) <> max(s_date))::INT AS dd, 1 + coalesce(min(nullif(s_date, 0)) <> max(nullif(s_date, 0)), false)::INT AS dds,
           1 + (min(s_part) <> max(s_part))::INT AS dq, 1 + coalesce(min(nullif(s_part, 0)) <> max(nullif(s_part, 0)), false)::INT AS dqs,
           1 + (min(s_type) <> max(s_type))::INT AS dt, 1 + coalesce(min(nullif(s_type, 0)) <> max(nullif(s_type, 0)), false)::INT AS dts
    FROM sig GROUP BY node_uri
),
base_sec AS (
    SELECT sector, count(*) AS events_total, count(DISTINCT node_uri) AS event_ids_distinct FROM ev GROUP BY sector
),
agg_sec AS (
    SELECT sector, count(*) AS shared_ids, sum(n_rec) AS events_on_shared_ids,
           count(*) FILTER (WHERE dp > 1) AS dp, count(*) FILTER (WHERE dps > 1) AS dps,
           count(*) FILTER (WHERE dd > 1) AS dd, count(*) FILTER (WHERE dds > 1) AS dds,
           count(*) FILTER (WHERE dq > 1) AS dq, count(*) FILTER (WHERE dqs > 1) AS dqs,
           count(*) FILTER (WHERE dt > 1) AS dt, count(*) FILTER (WHERE dts > 1) AS dts,
           max(n_rec) AS max_rec
    FROM per_id_sec WHERE n_rec > 1 GROUP BY sector
),
rec_sec AS (
    SELECT s.sector, count(DISTINCT s.obj_id) AS n
    FROM sig s SEMI JOIN (SELECT sector, node_uri FROM per_id_sec WHERE n_rec > 1) x USING (sector, node_uri)
    GROUP BY s.sector
)
SELECT 'counts' AS part, b.sector, l.sector_label, b.events_total, b.event_ids_distinct,
       coalesce(a.shared_ids, 0) AS shared_ids, coalesce(r.n, 0) AS records_with_shared_id,
       coalesce(a.events_on_shared_ids, 0) AS events_on_shared_ids,
       coalesce(a.dp, 0) AS shared_ids_disagree_place, coalesce(a.dd, 0) AS shared_ids_disagree_date,
       coalesce(a.dq, 0) AS shared_ids_disagree_participant, coalesce(a.dt, 0) AS shared_ids_disagree_type,
       coalesce(a.dps, 0) AS shared_ids_disagree_place_stated, coalesce(a.dds, 0) AS shared_ids_disagree_date_stated,
       coalesce(a.dqs, 0) AS shared_ids_disagree_participant_stated,
       coalesce(a.dts, 0) AS shared_ids_disagree_type_stated,
       a.max_rec AS max_records_per_id, NULL::BIGINT AS shared_ids_cross_sector, NULL AS node_uri
FROM base_sec b LEFT JOIN agg_sec a USING (sector) LEFT JOIN rec_sec r USING (sector)
LEFT JOIN sector_labels l ON l.sector = b.sector
UNION ALL
SELECT 'counts', NULL, 'All', (SELECT count(*) FROM ev), (SELECT count(*) FROM ids),
       count(*), (SELECT count(DISTINCT obj_id) FROM sh), sum(n_rec),
       count(*) FILTER (WHERE dp > 1), count(*) FILTER (WHERE dd > 1), count(*) FILTER (WHERE dq > 1),
       count(*) FILTER (WHERE dt > 1),
       count(*) FILTER (WHERE dps > 1), count(*) FILTER (WHERE dds > 1), count(*) FILTER (WHERE dqs > 1),
       count(*) FILTER (WHERE dts > 1),
       max(n_rec), (SELECT count(*) FROM ids WHERE n_rec > 1 AND n_sec > 1), NULL
FROM per_id_all WHERE n_rec > 1
UNION ALL
-- one row per very large ID: records in events_on_shared_ids, sectors in shared_ids_cross_sector,
-- disagree flags as 0/1
SELECT 'large_ids', NULL, NULL, NULL, NULL, NULL, NULL, p.n_rec,
       (p.dp > 1)::INT, (p.dd > 1)::INT, (p.dq > 1)::INT, (p.dt > 1)::INT,
       (p.dps > 1)::INT, (p.dds > 1)::INT, (p.dqs > 1)::INT, (p.dts > 1)::INT,
       p.n_rec, i.n_sec, p.node_uri
FROM per_id_all p JOIN ids i USING (node_uri) WHERE p.n_rec > 10000
ORDER BY part, sector NULLS LAST, max_records_per_id DESC;
