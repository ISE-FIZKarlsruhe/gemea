-- Every "#/..." pointer token in the DDB data, as a node about (side = 'about') or as a
-- link target (side = 'target'), per sector, class, property and token; for a target,
-- whether a node with that about exists in the same record (value_kind).
-- Question (sprint-01 draft 29, gemea #32): which "#/..." tokens besides the dangling
-- currentLocation reach the transform, so the spec can scope the fix and list the rest
-- as Follow-ups.
-- The token is reduced to its pattern (trailing "-<n>" folded) to keep the output short.
WITH tokens AS (
    SELECT sector, class, property, 'about' AS side, node_uri AS token, NULL AS value_kind, obj_id
    FROM statements
    WHERE node_uri LIKE '#%'
    UNION ALL
    SELECT sector, class, property, 'target' AS side, target_uri AS token, value_kind, obj_id
    FROM statements
    WHERE target_uri LIKE '#%'
)
SELECT
    sector,
    side,
    class,
    CASE WHEN side = 'about' THEN NULL ELSE property END AS property,
    regexp_replace(token, '-[0-9]+$', '-<n>') AS token_pattern,
    value_kind,
    count(*) AS statements,
    count(DISTINCT obj_id) AS records,
    min(token) AS example_value,
    min(obj_id) AS example_obj_id
FROM tokens
GROUP BY ALL
ORDER BY sector, side, class, property, token_pattern;
