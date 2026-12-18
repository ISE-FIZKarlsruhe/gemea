-- record_field_inventory: every leaf path of view, indexing-profile, source, properties, provider-info.
SELECT sector, block, json_path, value_kind,
       count(*) AS n_values,
       count(DISTINCT obj_id) AS n_objects,
       approx_count_distinct(value) AS n_distinct_values,
       any_value(value) AS example
FROM record_fields
GROUP BY ALL
ORDER BY sector, block, json_path
