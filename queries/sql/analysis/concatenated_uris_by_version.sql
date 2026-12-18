-- concatenated_uris_by_version: for each property that has concatenated URIs (CORTEX-05), every mapping version
-- and provider with that property filled by a URI, and how many of its records are affected (0 included).
-- Separates a mapping-version defect (every provider of a version affected) from a provider's own data.
-- Same definition of a concatenated value as concatenated_uris.sql.
WITH vals AS (
    SELECT sector, obj_id, class, property, target_uri,
           regexp_extract(target_uri, '^(https?://.+?)([\s;,|]*)https?://', 1) AS first_uri
    FROM statements WHERE regexp_matches(target_uri, '^https?://')
      AND class IN ('Event', 'ProvidedCHO', 'Aggregation')
),
flagged AS (
    SELECT sector, obj_id, class, property,
           bool_or(first_uri <> '' AND NOT regexp_matches(first_uri, '[?=]')
                   AND regexp_matches(first_uri, '[0-9X]/?$')) AS hit
    FROM vals GROUP BY ALL
),
props AS (SELECT DISTINCT sector, class, property FROM flagged WHERE hit)
SELECT f.sector, f.class, f.property, o.mapping_version, o.provider_id,
       count(*) AS n_objects_with_uri,
       count(*) FILTER (WHERE f.hit) AS n_objects_affected,
       min(f.obj_id) FILTER (WHERE f.hit) AS example_obj
FROM flagged f
JOIN props p USING (sector, class, property)
JOIN objects o USING (sector, obj_id)
GROUP BY ALL
ORDER BY f.sector, f.class, f.property, n_objects_affected DESC, n_objects_with_uri DESC
