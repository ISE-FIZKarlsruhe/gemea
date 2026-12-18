-- mapping_version_schemas: per DDB mapping version (cortex properties.mapping-version), the number of source
-- schemas (source.description.record.type) and sectors it occurs with, and its objects. One row per version.
-- A version with several schemas cannot name one stylesheet. Summary of mapping_version_by_source_type.
SELECT mapping_version,
       count(DISTINCT nullif(source_record_type, ''))            AS n_schemas,  -- empty and NULL not counted
       string_agg(DISTINCT coalesce(nullif(source_record_type, ''), '(empty)'), ' | '
                  ORDER BY coalesce(nullif(source_record_type, ''), '(empty)'))  AS schemas,
       count(DISTINCT sector)                                      AS n_sectors,
       count(*)                                                    AS n_objects
FROM objects
GROUP BY mapping_version
ORDER BY n_objects DESC
