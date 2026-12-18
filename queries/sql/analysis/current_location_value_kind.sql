-- ProvidedCHO currentLocation values per sector by encoding: literal (text only) vs IRI
-- (ext_uri / node_ext / node_int). Question (sprint-01 draft 29): how many literal
-- edm:currentLocation values does the transform write, now that edm:currentLocation is a
-- member of the object property mocho:hasPlace (cls-D14 amendment)?
SELECT
    sector,
    value_kind,
    count(*) AS statements,
    count(DISTINCT obj_id) AS records,
    min(coalesce(label, target_uri)) AS example_value,
    min(obj_id) AS example_obj_id
FROM statements
WHERE class = 'ProvidedCHO' AND property = 'currentLocation'
GROUP BY sector, value_kind
ORDER BY sector, value_kind;
