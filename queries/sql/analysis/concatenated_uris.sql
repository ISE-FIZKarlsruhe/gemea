-- concatenated_uris: values that hold two or more external URIs in one string (CORTEX-05 concatenated URIs).
-- separator = what stands between the first URI and the next 'http': none, space, or other (; , |).
-- same_uri = all URIs in the value are equal after dropping the scheme, 'www.' and a trailing slash.
-- A URI passed inside another URI (after ?, =, & or a path slash preceded by a word, e.g. a viewer or
-- web archive link) is not concatenation: the first URI must hold no ? or =, and must end in a digit, X or
-- a slash after a digit.
WITH cand AS (
    SELECT sector, obj_id, class, property, value_kind, target_ns, target_uri,
           regexp_extract(target_uri, '^(https?://.+?)([\s;,|]*)https?://', 1) AS first_uri,
           regexp_extract(target_uri, '^(https?://.+?)([\s;,|]*)https?://', 2) AS sep
    FROM statements
    WHERE regexp_matches(target_uri, '^https?://.+https?://')
),
hit AS (
    SELECT *, [regexp_replace(regexp_replace(trim(x, ' ;,|'), '^www\.', ''), '/$', '')
               FOR x IN regexp_split_to_array(target_uri, 'https?://') IF x <> ''] AS parts
    FROM cand
    WHERE NOT regexp_matches(first_uri, '[?=]') AND regexp_matches(first_uri, '[0-9X]/?$')
)
SELECT h.sector, o.mapping_version, h.class, h.property, h.value_kind, h.target_ns,
       CASE WHEN h.sep = '' THEN 'none' WHEN trim(h.sep) = '' THEN 'space' ELSE 'other' END AS separator,
       len(list_distinct(h.parts)) = 1 AS same_uri,
       count(*) AS n_values,
       count(DISTINCT h.obj_id) AS n_objects,
       max(len(h.parts)) AS max_uris,
       min(h.obj_id) AS example_obj,
       arg_min(h.target_uri, h.obj_id) AS example
FROM hit h JOIN objects o USING (sector, obj_id)
GROUP BY ALL
ORDER BY h.sector, n_values DESC, h.class, h.property
