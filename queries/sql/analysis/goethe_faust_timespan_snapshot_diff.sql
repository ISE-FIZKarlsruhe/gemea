-- goethe_faust_timespan_snapshot_diff: why Event time-span links differ between the Goethe-Faust API
-- download (data/analysis_goethe_faust, Feb 2026) and the sector dumps (default --root data/analysis).
-- Run from the gemea folder with the default root.
-- part = 'record_meta':   objects metadata of the example record on each side.
-- part = 'record_counts': statements per class/property of the example record on each side.
-- part = 'pattern':       records in both snapshots, by whether their Event occuredAt links and
--                         TimeSpan nodes agree, per mapping_version pair and per side that has more.
-- part = 'summary':       the same split, by whether mapping_version / ingest_date / revision_id agree.
-- Raw check: data/sqlite/s6.sqlite objs.bufgz of
--   22UBGG2EKT23IN3WFBUDEMSWE3WZLMY5 (same mapping_version 4.12 / revision_id 6 / ingest_date on both sides).
--   edm.RDF classes: Agent, Aggregation, Concept, Event, Place, ProvidedCHO, WebResource (no TimeSpan);
--   both Events carry only happenedAt + hasType; 'occuredAt', 'occurredAt', 'TimeSpan' and 'zeitvokabular'
--   occur nowhere in the record. So the dump lacks the time spans; the extractor does not drop them.
WITH api_obj AS (
    SELECT * FROM read_parquet('data/analysis_goethe_faust/objects/*/*.parquet', hive_partitioning = true)
),
api_st AS (
    SELECT * FROM read_parquet('data/analysis_goethe_faust/statements/*/*/*.parquet', hive_partitioning = true)
),
dump_obj AS (
    SELECT o.* FROM objects o SEMI JOIN api_obj a USING (obj_id)
),
dump_st AS (
    SELECT s.* FROM statements s SEMI JOIN api_obj a USING (obj_id)
),
example AS (SELECT '2OF67YLD4HHL7R7OKDZOBE7XRDHAHTQT' AS obj_id),
record_meta AS (
    SELECT 'record_meta' AS part, side, obj_id,
           'mapping_version=' || coalesce(mapping_version, '-')
           || '; revision_id=' || coalesce(revision_id, '-')
           || '; ingest_date=' || coalesce(ingest_date, '-') AS key,
           NULL::VARCHAR AS detail, 1::BIGINT AS n
    FROM (SELECT 'api' AS side, * FROM api_obj UNION ALL BY NAME SELECT 'dump' AS side, * FROM dump_obj)
    WHERE obj_id = (SELECT obj_id FROM example)
),
record_counts AS (
    SELECT 'record_counts' AS part, side, obj_id, class || '.' || property AS key,
           NULL::VARCHAR AS detail, count(*) AS n
    FROM (SELECT 'api' AS side, obj_id, class, property FROM api_st
          UNION ALL SELECT 'dump', obj_id, class, property FROM dump_st)
    WHERE obj_id = (SELECT obj_id FROM example)
    GROUP BY ALL
),
ts_counts AS (
    SELECT side, obj_id,
           count(*) FILTER (WHERE class = 'Event' AND property IN ('occuredAt', 'occurredAt')) AS n_occ,
           count(DISTINCT node_uri) FILTER (WHERE class = 'TimeSpan') AS n_ts
    FROM (SELECT 'api' AS side, obj_id, class, property, node_uri FROM api_st
          UNION ALL SELECT 'dump', obj_id, class, property, node_uri FROM dump_st)
    GROUP BY ALL
),
paired AS (
    SELECT d.obj_id,
           coalesce(ta.n_occ, 0) AS a_occ, coalesce(td.n_occ, 0) AS d_occ,
           coalesce(ta.n_ts, 0) AS a_ts, coalesce(td.n_ts, 0) AS d_ts,
           a.mapping_version AS a_mv, d.mapping_version AS d_mv,
           a.mapping_version IS NOT DISTINCT FROM d.mapping_version AS same_mv,
           a.ingest_date IS NOT DISTINCT FROM d.ingest_date AS same_ingest,
           a.revision_id IS NOT DISTINCT FROM d.revision_id AS same_rev
    FROM dump_obj d
    JOIN api_obj a USING (obj_id)
    LEFT JOIN ts_counts ta ON ta.obj_id = d.obj_id AND ta.side = 'api'
    LEFT JOIN ts_counts td ON td.obj_id = d.obj_id AND td.side = 'dump'
),
pattern AS (
    SELECT 'pattern' AS part,
           CASE WHEN a_occ = d_occ AND a_ts = d_ts THEN 'same'
                WHEN a_occ > d_occ OR a_ts > d_ts THEN 'api_more'
                ELSE 'dump_more' END AS side,
           min(obj_id) AS obj_id,
           'api_mv=' || coalesce(a_mv, '-') || '; dump_mv=' || coalesce(d_mv, '-') AS key,
           CASE WHEN d_occ = 0 AND d_ts = 0 AND (a_occ > 0 OR a_ts > 0) THEN 'dump_has_none'
                WHEN a_occ = 0 AND a_ts = 0 AND (d_occ > 0 OR d_ts > 0) THEN 'api_has_none'
                ELSE NULL END AS detail,
           count(*) AS n
    FROM paired
    GROUP BY ALL
),
summ AS (
    SELECT 'summary' AS part,
           CASE WHEN a_occ = d_occ AND a_ts = d_ts THEN 'same'
                WHEN a_occ > d_occ OR a_ts > d_ts THEN 'api_more'
                ELSE 'dump_more' END AS side,
           min(obj_id) AS obj_id,
           'same_mapping_version=' || same_mv || '; same_ingest_date=' || same_ingest
           || '; same_revision_id=' || same_rev AS key,
           NULL::VARCHAR AS detail,
           count(*) AS n
    FROM paired
    GROUP BY ALL
)
SELECT * FROM record_meta
UNION ALL SELECT * FROM (SELECT * FROM record_counts ORDER BY key, side)
UNION ALL SELECT * FROM (SELECT * FROM summ ORDER BY side, n DESC)
UNION ALL SELECT * FROM (SELECT * FROM pattern ORDER BY side, n DESC);
