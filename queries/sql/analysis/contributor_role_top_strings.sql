-- contributor_role_top_strings: the top 20 role strings inside dc:contributor values over all sectors, with counts,
-- 2026-12-09). Run with --root data/analysis. Companion of contributor_role_in_value.sql (same value text).
-- Role string = each non-date "(...)" or "[...]" part of the value, lower-cased and trimmed; a value without such a
-- part but with a role word (pattern list in contributor_role_in_value.sql) contributes its first matching role word.
-- Example = the value (original case) and obj_id of the lowest-hash record carrying the string.
WITH agent_names AS (
    SELECT obj_id, node_uri, min(label) AS label
    FROM statements WHERE class = 'Agent' AND property = 'prefLabel' AND label IS NOT NULL
    GROUP BY ALL
),
vals AS (
    SELECT s.sector, s.obj_id, coalesce(nullif(trim(s.label), ''), a.label, '') AS val
    FROM statements s LEFT JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'ProvidedCHO' AND s.property = 'contributor'
),
parts AS (
    SELECT sector, obj_id, val,
           list_filter(list_transform(regexp_extract_all(lower(val), '[(\[]([^()\[\]]*)[)\]]', 1), p -> trim(p)),
                       p -> p <> '' AND NOT regexp_matches(p, '^(ca\.?\s*)?[0-9][0-9 ?./\-–]*$')) AS bracket,
           regexp_extract(lower(val), 'fotograf|photograph|hrsg|herausgeber|editor|bearb|übers|translat|illustr|zeichner|komponist|composer|stecher|drucker|verlag|verleger|publisher|mitarb|autor|author|regie|director|sprecher|kamera|maler|lithogr|kartogr|vorbesitz|widmungs|dedikat|schreiber|interpret|sänger|dirig|arrang|kompil|red\.|redakt') AS word
    FROM vals
),
roles AS (
    SELECT sector, obj_id, val, unnest(bracket) AS role, 'bracket' AS source FROM parts WHERE bracket <> []
    UNION ALL
    SELECT sector, obj_id, val, word, 'role word, no bracket' FROM parts WHERE bracket = [] AND word <> ''
),
ranked AS (
    SELECT role, source, sector, obj_id, val,
           row_number() OVER (PARTITION BY role, source ORDER BY hash(obj_id || val)) AS rn
    FROM roles
)
SELECT role, source, count(*) AS n_values, count(DISTINCT obj_id) AS n_records,
       count(*) FILTER (WHERE sector = 1) AS s1_archive, count(*) FILTER (WHERE sector = 2) AS s2_library,
       count(*) FILTER (WHERE sector = 3) AS s3_monument, count(*) FILTER (WHERE sector = 4) AS s4_research,
       count(*) FILTER (WHERE sector = 5) AS s5_media_library, count(*) FILTER (WHERE sector = 6) AS s6_museum,
       count(*) FILTER (WHERE sector = 7) AS s7_other,
       any_value(obj_id) FILTER (WHERE rn = 1) AS example_obj_id,
       any_value(val) FILTER (WHERE rn = 1) AS example_value
FROM ranked
GROUP BY role, source
ORDER BY n_values DESC
LIMIT 20;
