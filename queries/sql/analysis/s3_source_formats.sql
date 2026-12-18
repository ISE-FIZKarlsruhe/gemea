-- s3_source_formats: the source metadata format each sector 3 (Monument protection) provider delivers to DDB,
-- from the portal fields md_format and source_format, with the DDB mapping version: records per combination.
WITH f AS (
    SELECT obj_id,
           any_value(value) FILTER (WHERE field_key = 'md_format') AS md_format,
           any_value(value) FILTER (WHERE field_key = 'source_format') AS source_format
    FROM record_fields
    WHERE sector = 3 AND block = 'view' AND field_key IN ('md_format', 'source_format')
    GROUP BY obj_id
)
SELECT o.provider_id, p.provider_name, f.md_format, f.source_format, o.mapping_version, count(*) AS n_records
FROM objects o
LEFT JOIN f USING (obj_id)
LEFT JOIN (SELECT provider_id, any_value(value) AS provider_name FROM providers
           WHERE json_path = 'provider-info.provider-name' GROUP BY 1) p USING (provider_id)
WHERE o.sector = 3
GROUP BY ALL
ORDER BY n_records DESC
