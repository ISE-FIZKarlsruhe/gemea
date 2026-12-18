-- ext_uri_namespaces: external URI namespaces per class and property.
-- namespace = prefix from _PREFIXES or _EXTRA_PREFIXES if matched, else the URI base (scheme + host + first path segment).
SELECT sector, class, property, value_kind,
       coalesce(target_ns, uri_base) AS namespace,
       target_ns IS NOT NULL AS has_prefix,
       count(*) AS n_values,
       count(DISTINCT obj_id) AS n_objects,
       any_value(target_uri) AS example
FROM statements
WHERE uri_base IS NOT NULL
GROUP BY ALL
ORDER BY sector, class, property, n_values DESC
