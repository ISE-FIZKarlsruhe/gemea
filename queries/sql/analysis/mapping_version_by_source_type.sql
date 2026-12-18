-- mapping_version_by_source_type: which DDB mapping versions (cortex properties.mapping-version, the XSLT
-- version the transform emits as urn:ddbedm:xslt:<ver>) occur with which source schema
-- (source.description.record.type), per sector. Answers whether a mapping version names one XSLT per source
-- format or one DDB-wide release, and whether a dataset mixes source schemas.
SELECT o.sector, s.sector_label,
       o.source_record_type,
       o.mapping_version,
       count(*)                     AS n_objects,
       count(DISTINCT o.dataset_id) AS n_datasets,
       min(o.ingest_date)           AS first_ingest,
       max(o.ingest_date)           AS last_ingest
FROM objects o
LEFT JOIN sector_labels s ON s.sector = o.sector
GROUP BY o.sector, s.sector_label, o.source_record_type, o.mapping_version
ORDER BY o.sector, n_objects DESC
