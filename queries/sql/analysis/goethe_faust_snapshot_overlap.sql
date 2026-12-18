-- goethe_faust_snapshot_overlap: the Goethe-Faust records in two snapshots, the sector dumps behind the full analysis
-- layer (run with the default --root data/analysis) and the API download of February 2026
-- (data/analysis_goethe_faust, from goethe-faust/data/items-all-goethe-faust.json), per match status and mapping
-- version on each side. Explains why counts over the subset differ between faust_quality_samples.sql (dump
-- records, filtered by goethe-faust/data/ids-all-goethe-faust.txt) and goethe_faust_cortex_errors.sql /
-- goethe_faust_ddbedm_errors.sql (API records). Run from the gemea folder.
WITH api AS (
    SELECT obj_id, mapping_version FROM read_parquet('data/analysis_goethe_faust/objects/*/*.parquet', hive_partitioning = true)
),
dump AS (
    SELECT o.obj_id, o.mapping_version FROM objects o SEMI JOIN api a USING (obj_id)
)
SELECT CASE WHEN d.obj_id IS NULL THEN 'only_api' ELSE 'both' END AS match_status,
       coalesce(d.mapping_version, '-') AS dump_mapping_version,
       coalesce(a.mapping_version, '-') AS api_mapping_version,
       count(*) AS n_records
FROM api a LEFT JOIN dump d USING (obj_id)
GROUP BY ALL
ORDER BY n_records DESC
