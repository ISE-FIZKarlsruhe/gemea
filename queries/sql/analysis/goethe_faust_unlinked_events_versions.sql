-- goethe_faust_unlinked_events_versions: the Goethe-Faust records with DDBEDM-10 unlinked Events in the sector dumps
-- (Event node that no hasMet of the record points to; rule of ddb_issue_counts.sql / faust_quality_samples.sql),
-- grouped by sector, mapping version in the dump (objects.mapping_version, cortex properties.mapping-version) and
-- mapping version of the same record in the API download of February 2026 (data/analysis_goethe_faust), with the
-- record's unlinked Events in each snapshot. Tests whether the drop from 2,725 records (dumps) to 0 (API) follows
-- the mapping version. Run with the default --root data/analysis, from the gemea folder.
WITH faust AS (
    SELECT DISTINCT trim(column0) AS obj_id
    FROM read_csv('../goethe-faust/data/ids-all-goethe-faust.txt', header = false, all_varchar = true)
),
api_obj AS (
    SELECT obj_id, mapping_version FROM read_parquet('data/analysis_goethe_faust/objects/*/*.parquet', hive_partitioning = true)
),
api_st AS (
    SELECT obj_id, class, property, node_uri, target_uri
    FROM read_parquet('data/analysis_goethe_faust/statements/*/*/*.parquet', hive_partitioning = true)
    WHERE class = 'Event' OR (class = 'ProvidedCHO' AND property = 'hasMet')
),
dump_st AS (
    SELECT s.sector, s.obj_id, s.class, s.property, s.node_uri, s.target_uri
    FROM statements s SEMI JOIN faust f ON f.obj_id = s.obj_id
    WHERE s.class = 'Event' OR (s.class = 'ProvidedCHO' AND s.property = 'hasMet')
),
dump_unlinked AS (
    SELECT e.sector, e.obj_id, count(*) AS n_events
    FROM (SELECT DISTINCT sector, obj_id, node_uri FROM dump_st WHERE class = 'Event' AND node_uri IS NOT NULL) e
    ANTI JOIN (SELECT obj_id, target_uri FROM dump_st WHERE property = 'hasMet' AND target_uri IS NOT NULL) m
        ON m.obj_id = e.obj_id AND m.target_uri = e.node_uri
    GROUP BY ALL
),
api_unlinked AS (
    SELECT e.obj_id, count(*) AS n_events
    FROM (SELECT DISTINCT obj_id, node_uri FROM api_st WHERE class = 'Event' AND node_uri IS NOT NULL) e
    ANTI JOIN (SELECT obj_id, target_uri FROM api_st WHERE property = 'hasMet' AND target_uri IS NOT NULL) m
        ON m.obj_id = e.obj_id AND m.target_uri = e.node_uri
    GROUP BY ALL
)
SELECT d.sector,
       coalesce(o.mapping_version, '(none)') AS dump_mapping_version,
       coalesce(a.mapping_version, '(not in API)') AS api_mapping_version,
       count(*) AS n_records,
       sum(d.n_events) AS dump_unlinked_events,
       coalesce(sum(u.n_events), 0) AS api_unlinked_events,
       min(d.obj_id) AS example_obj
FROM dump_unlinked d
JOIN objects o ON o.sector = d.sector AND o.obj_id = d.obj_id
LEFT JOIN api_obj a ON a.obj_id = d.obj_id
LEFT JOIN api_unlinked u ON u.obj_id = d.obj_id
GROUP BY ALL
ORDER BY n_records DESC
