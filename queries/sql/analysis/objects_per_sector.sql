-- objects_per_sector: DDB objects GEMEA holds, per sector and in total, for Table 2 "Objects" of the ESWC 2027 paper,
-- next to the counts in the ISWC 2026 Table 2 (from the prescan) (2026-12-14).
-- Run with --root data/analysis.
-- Definition settled 2026-12-03: the objects are the rows of the analysis
-- Parquet = the transform rerun of DDB version 20260523 (27,526,560 objects). One row per record (objects view);
-- hierarchy ancestors (edm:PhysicalThing nodes copied into the records below them) are statements, not objects rows,
-- so they are not counted.
-- n_rows = objects rows; n_objects = distinct obj_id (equal unless a record occurs twice);
-- n_mt007 = records with media type 7 "No digital representation"; n_with_media = the rest.
-- iswc_2026 = the ISWC 2026 Table 2 count as given in that paper; diff = n_objects - iswc_2026.
WITH iswc(sector, iswc_2026) AS (VALUES
    (1, 3456119), (2, 18338116), (3, 79393), (4, 1165891), (5, 1709846), (6, 2011841), (7, 85408)
),
c AS (
    SELECT o.sector, count(*) AS n_rows, count(DISTINCT obj_id) AS n_objects,
           count(*) FILTER (WHERE mediatype = 7) AS n_mt007,
           count(*) FILTER (WHERE mediatype IS NULL OR mediatype <> 7) AS n_with_media
    FROM objects o GROUP BY GROUPING SETS ((o.sector), ())
)
SELECT c.sector, coalesce(l.sector_label, 'All') AS sector_label, n_rows, n_objects, n_mt007, n_with_media,
       coalesce(i.iswc_2026, (SELECT sum(iswc_2026) FROM iswc))::BIGINT AS iswc_2026,
       n_objects - coalesce(i.iswc_2026, (SELECT sum(iswc_2026) FROM iswc)) AS diff
FROM c LEFT JOIN sector_labels l USING (sector) LEFT JOIN iswc i USING (sector)
ORDER BY c.sector NULLS LAST;
