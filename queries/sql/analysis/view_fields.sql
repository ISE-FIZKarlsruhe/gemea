-- view_fields: portal display fields (view.item.fields) by id × name × usage.
-- n_names > 1 for one field_key means the id is not stable in meaning.
SELECT r.sector, r.field_key, r.field_name, r.usage,
       count(*) AS n_values,
       count(DISTINCT r.obj_id) AS n_objects,
       count(DISTINCT o.mapping_version) AS n_mapping_versions,
       count(DISTINCT r.field_name) OVER (PARTITION BY r.sector, r.field_key) AS n_names,
       any_value(r.value) AS example
FROM record_fields r
JOIN objects o USING (obj_id)
WHERE r.block = 'view' AND r.field_key IS NOT NULL
GROUP BY r.sector, r.field_key, r.field_name, r.usage
ORDER BY r.sector, r.field_key, n_values DESC
