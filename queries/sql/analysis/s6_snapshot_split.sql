-- s6_snapshot_split: sector 6 objects ingested by DDB up to, or after, the end of the September 2024 download
-- (last download day 2024-09-15 in data/processed/sqlite_download_dates_20261126.csv).
-- If s6.sqlite is the September 2024 snapshot topped up in March 2026, the "after" count matches the
-- rows downloaded on 2026-03-26/27.
SELECT count(*) FILTER (WHERE ingest_date <= '2024-09-16') AS ingested_up_to_2024_09_15,
       count(*) FILTER (WHERE ingest_date >  '2024-09-16') AS ingested_after_2024_09_15,
       count(*)                                             AS n_objects
FROM objects
WHERE sector = 6
