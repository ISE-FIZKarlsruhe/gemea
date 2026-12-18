-- facets: indexing-profile facets per sector, with value counts.
SELECT sector, field_key AS facet, value_kind,
       count(*) AS n_values,
       count(DISTINCT obj_id) AS n_objects,
       approx_count_distinct(value) AS n_distinct_values,
       any_value(value) AS example
FROM record_fields
WHERE block = 'indexing-profile' AND field_key IS NOT NULL
GROUP BY ALL
ORDER BY sector, n_objects DESC
