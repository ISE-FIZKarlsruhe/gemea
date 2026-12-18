-- mapping_version_ingest_dates: when were records of each DDB mapping (XSLT) version last ingested?
-- Tests whether the version a record carries reflects the time of its last ingest, because DDB does not
-- re-map and re-index the whole corpus with each XSLT update.
-- One row per release (is_release_total = true) and per version (rows with no version: release '(none)'); ingest_date is DDB's
-- properties.ingest-date (timestamp of the record's last ingest).
WITH o AS (
    SELECT coalesce(split_part(mapping_version, '.', 1) || '.x', '(none)') AS release,
           mapping_version,
           try_cast(substr(ingest_date, 1, 19) AS TIMESTAMP) AS ingested
    FROM objects
)
SELECT release, mapping_version,
       grouping(mapping_version) = 1 AS is_release_total,
       count(*) AS n_objects,
       count(ingested) AS n_with_date,
       min(ingested)::DATE AS first_ingest,
       quantile_disc(ingested, 0.25)::DATE AS q1_ingest,
       quantile_disc(ingested, 0.5)::DATE AS median_ingest,
       quantile_disc(ingested, 0.75)::DATE AS q3_ingest,
       max(ingested)::DATE AS last_ingest
FROM o
GROUP BY GROUPING SETS ((release), (release, mapping_version))
ORDER BY release, is_release_total DESC, mapping_version
