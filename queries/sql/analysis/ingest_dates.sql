-- ingest_dates: objects per sector by year of DDB's ingest_date (cortex properties.ingest-date).
-- Dates the records themselves; the download day of a snapshot is only in SQLite objs.download_timestamp
-- (scripts/py/sqlite_download_dates.py). The last-ingest column shows how recent each sector's snapshot is.
SELECT o.sector, s.sector_label,
       substr(o.ingest_date, 1, 4)                                        AS ingest_year,
       count(*)                                                           AS n_objects,
       round(100.0 * count(*) / sum(count(*)) OVER (PARTITION BY o.sector), 1) AS pct_of_sector,
       max(o.ingest_date)                                                 AS last_ingest_in_year
FROM objects o
LEFT JOIN sector_labels s ON s.sector = o.sector
GROUP BY o.sector, s.sector_label, ingest_year
ORDER BY o.sector, ingest_year
