-- related_object_field_share: records carrying the portal field "Verwandtes Objekt/Literatur" (view field
-- flex_mus_neu_330) as a share of all records, per sector and in total (sector empty, label 'All sectors').
-- Companion to related_object_field (per-sector text/link split);
-- The two counts are aggregated separately and then joined: a LEFT JOIN of objects to record_fields grouped by
-- sector made DuckDB fail on corrupt partition statistics ("Perfect hash aggregate … exceeded total groups").
WITH f AS (
    SELECT sector, count(DISTINCT obj_id) AS records_with_field
    FROM record_fields
    WHERE block = 'view' AND field_key = 'flex_mus_neu_330'
    GROUP BY sector
),
sector_records AS (SELECT sector, count(*) AS records FROM objects GROUP BY sector),
per_sector AS (
    SELECT s.sector::INTEGER AS sector, sl.sector_label,
           coalesce(f.records_with_field, 0) AS records_with_field, s.records
    FROM sector_records s
    LEFT JOIN f ON f.sector = s.sector
    LEFT JOIN sector_labels sl ON sl.sector = s.sector
)
SELECT sector, sector_label, records_with_field, records,
       round(100.0 * records_with_field / records, 2) AS pct
FROM per_sector
UNION ALL
SELECT NULL, 'All sectors', sum(records_with_field), sum(records),
       round(100.0 * sum(records_with_field) / sum(records), 2)
FROM per_sector
ORDER BY sector NULLS LAST
