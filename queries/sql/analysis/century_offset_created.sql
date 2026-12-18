-- century_offset_created: century offsets of CORTEX-22 `century offset in time-span` split by text source, and on
-- dcterms:created per provider; for GeMeA draft 46 `century time-span offset` (gemea #55;
-- quality specs, 2026-12-16). The CORTEX-22 SHACL shape reads only dcterms:created, so the `created` total is the number
-- a full-corpus SHACL run should approach.
-- Input: data/processed/analysis/century_timespan_offset_20261128.csv (century_timespan_offset.sql at gemea 80bb390,
--   full corpus; committed together with that query). That query keeps one row per (record, text_source), so summing
--   n_records per text_source counts each record once per source; a record can count under both sources.
-- Only status next_century or wrong_part_of_century.
-- part = 'text_source': records per text_source (created / view_wann), split by status.
-- part = 'provider':    records on `created` per sector x provider, same split, plus All.
WITH src AS (
    SELECT sector, provider_id, provider_name, text_source, status, n_records
    FROM read_csv_auto('data/processed/analysis/century_timespan_offset_20261128.csv')
    WHERE status IN ('next_century', 'wrong_part_of_century')
),
by_source AS (
    SELECT 'text_source' AS part, NULL::BIGINT AS sector, NULL AS provider_id, NULL AS provider_name, text_source,
           sum(n_records) FILTER (WHERE status = 'next_century') AS next_century,
           sum(n_records) FILTER (WHERE status = 'wrong_part_of_century') AS wrong_part_of_century,
           sum(n_records) AS records
    FROM src GROUP BY text_source
),
by_provider AS (
    SELECT 'provider' AS part, sector, provider_id,
           CASE WHEN grouping(sector) = 0 THEN any_value(provider_name) END AS provider_name, 'created' AS text_source,
           coalesce(sum(n_records) FILTER (WHERE status = 'next_century'), 0) AS next_century,
           coalesce(sum(n_records) FILTER (WHERE status = 'wrong_part_of_century'), 0) AS wrong_part_of_century,
           sum(n_records) AS records
    FROM src WHERE text_source = 'created'
    GROUP BY GROUPING SETS ((sector, provider_id), ())
)
SELECT part, sector,
       CASE WHEN part = 'provider' AND sector IS NULL THEN 'All'
            ELSE (SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = s.sector::VARCHAR) END AS sector_label,
       provider_id, provider_name, text_source, next_century, wrong_part_of_century, records
FROM (SELECT * FROM by_source UNION ALL SELECT * FROM by_provider) s
ORDER BY part DESC, text_source, sector NULLS FIRST, records DESC, provider_id;
