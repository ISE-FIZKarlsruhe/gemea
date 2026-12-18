-- goethe_faust_sectors_digitized: records per sector, digitized or not, and in total (sector 0).
-- replaces the aggregation in
-- goethe-faust/scripts/plot_latex_figs.py (fig2_sector), which reads items-dataframe.parquet.
-- Digitized = portal view field "digitalisat" with value "true", as in goethe-faust/scripts/build_dataframe.py
-- (get_digitized); a record without that field counts as not digitized.
-- Run with --root data/analysis_goethe_faust.
WITH dig AS (
    SELECT DISTINCT sector, obj_id FROM record_fields
    WHERE block = 'view' AND field_key = 'digitalisat' AND value = 'true'
),
per_sector AS (
    SELECT o.sector::INTEGER AS sector,
           count(*) AS n_records,
           count(d.obj_id) AS n_digitized
    FROM objects o LEFT JOIN dig d ON d.sector = o.sector AND d.obj_id = o.obj_id
    GROUP BY ALL
),
with_total AS (
    SELECT * FROM per_sector
    UNION ALL
    SELECT 0, sum(n_records), sum(n_digitized) FROM per_sector
)
SELECT t.sector, coalesce(l.sector_label, 'All sectors') AS sector_label,
       t.n_digitized, t.n_records - t.n_digitized AS n_not_digitized, t.n_records
FROM with_total t LEFT JOIN sector_labels l ON l.sector = t.sector
ORDER BY t.sector
