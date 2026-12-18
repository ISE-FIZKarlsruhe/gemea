-- ProvidedCHO currentLocation values that name no node in the record (value_kind
-- dangling_id), per sector and token shape: the "#/currentLocation/" pointer, another
-- "#/..." pointer, a 32-character DDB ID, or anything else.
-- Question (sprint-01 draft 29, gemea #32): is every dangling currentLocation the
-- "#/currentLocation/" token, or are there dangling IDs the fix must also cover?
-- with_text: values with a non-empty label; a dangling value has no target node whose
-- prefLabel the Parquet could borrow, so a label here can only be the value's own "$".
SELECT
    sector,
    CASE
        WHEN target_uri = '#/currentLocation/'         THEN 'hash_current_location'
        WHEN target_uri LIKE '#%'                      THEN 'hash_other'
        WHEN regexp_matches(target_uri, '^[A-Z2-7]{32}$') THEN 'ddb_id'
        ELSE 'other'
    END AS token_shape,
    count(*) AS statements,
    count(DISTINCT obj_id) AS records,
    count(*) FILTER (WHERE trim(coalesce(label, '')) <> '') AS with_text,
    min(target_uri) AS example_value,
    min(obj_id) AS example_obj_id
FROM statements
WHERE class = 'ProvidedCHO' AND property = 'currentLocation' AND value_kind = 'dangling_id'
GROUP BY ALL
ORDER BY sector, token_shape;
