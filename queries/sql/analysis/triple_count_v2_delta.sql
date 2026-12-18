-- triple_count_v2_delta: triples per sector and graph, GeMeA v2.0 transform (2026-12-16) against v1.0 (version 20260523).
-- v1.0 = column b_20260525 of data/processed/analysis/triple_count_gap_20261202.csv (the corpus count, 27,526,560 objects,
--        3,149,985,845 triples; transform-workflow.md l.176).
-- v2.0 = data/processed/release/transform_v2.0_stats_by_graph_20261216.csv: records.processed and triples.by_graph of the
-- v2.0 writes the shared PROV nodes and facts once into prov-shared.nq (draft 39), not per sector, so the sector stats
-- do not hold them; they are the row 'prov-shared' (50,531,502 lines, regen log 2026-12-16 20:07:39), added to the
-- Total prov. v1.0 had no prov-shared file; its prov counts include the shared nodes per sector.
-- Sector labels: view-independent copy of gemea/data/reference/ddb-sectors-preferred.csv (en).
-- Run from the gemea folder.
WITH
labels(sector, sector_label, v1_label) AS (
    VALUES (1, 'Archive', 'Archive'), (2, 'Library', 'Library'), (3, 'Monument Preservation', 'Monument Preserv.'),
           (4, 'Research', 'Research'), (5, 'Media Library', 'Media Library'), (6, 'Museum', 'Museum'),
           (7, 'Other', 'Others')
),
v1 AS (
    SELECT sector, measure, b_20260525 AS v1
    FROM read_csv_auto('data/processed/analysis/triple_count_gap_20261202.csv')
    WHERE measure IN ('objects', 'graph/ddbedm', 'graph/mocho', 'graph/prov')
),
v2_wide AS (
    SELECT l.sector_label, l.v1_label, l.sector AS n, s.*
    FROM read_csv_auto('data/processed/release/transform_v2.0_stats_by_graph_20261216.csv') s
    JOIN labels l USING (sector)
),
v2 AS (
    SELECT n, sector_label, v1_label, 'objects' AS measure, records AS v2 FROM v2_wide
    UNION ALL SELECT n, sector_label, v1_label, 'graph/ddbedm', ddbedm FROM v2_wide
    UNION ALL SELECT n, sector_label, v1_label, 'graph/mocho', mocho FROM v2_wide
    UNION ALL SELECT n, sector_label, v1_label, 'graph/prov', prov FROM v2_wide
),
per_sector AS (
    SELECT v2.n, v2.sector_label, v2.measure, v1.v1, v2.v2
    FROM v2 JOIN v1 ON v1.sector = v2.v1_label AND v1.measure = v2.measure
),
totals AS (
    SELECT 0 AS n, 'Total' AS sector_label, measure,
           (SELECT v1 FROM v1 WHERE sector = 'Total' AND v1.measure = p.measure) AS v1,
           sum(v2) + CASE WHEN measure = 'graph/prov' THEN 50531502 ELSE 0 END AS v2
    FROM per_sector p
    GROUP BY measure
),
shared AS (
    SELECT 8 AS n, 'prov-shared (v2.0 only)' AS sector_label, 'graph/prov' AS measure, NULL::BIGINT AS v1,
           50531502::BIGINT AS v2
),
all_rows AS (
    SELECT * FROM per_sector UNION ALL SELECT * FROM totals UNION ALL SELECT * FROM shared
),
with_total AS (
    SELECT * FROM all_rows
    UNION ALL
    SELECT n, sector_label, 'total (3 graphs)', sum(v1), sum(v2)
    FROM all_rows WHERE measure LIKE 'graph/%' AND n BETWEEN 0 AND 7
    GROUP BY n, sector_label
)
SELECT sector_label AS sector, measure, v1::BIGINT AS v1_20260523, v2::BIGINT AS v2_20261216,
       (v2 - v1)::BIGINT AS delta,
       round(100.0 * (v2 - v1) / v1, 2) AS pct
FROM with_total
ORDER BY n, CASE measure WHEN 'objects' THEN 0 WHEN 'graph/ddbedm' THEN 1 WHEN 'graph/mocho' THEN 2
                        WHEN 'graph/prov' THEN 3 ELSE 4 END;
