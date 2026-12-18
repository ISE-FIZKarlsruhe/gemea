-- property_inventory: every EDM property per class, by value kind and target.
SELECT sector, class, property, value_kind, target_class, target_ns,
       count(*) AS n_values,
       count(DISTINCT obj_id) AS n_objects,
       approx_count_distinct(coalesce(target_uri, label)) AS n_distinct_values,
       any_value(coalesce(label, target_uri)) AS example
FROM statements
GROUP BY ALL
ORDER BY sector, class, property, n_values DESC
