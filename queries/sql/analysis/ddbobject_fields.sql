-- ddbobject_fields: how often each ddbObject field holds a value, per sector.
-- ddbObject itself is not extracted; objects.ddbobject_filled lists its non-empty keys per record.
-- in_crosswalk marks the fields the crosswalk treats as shortcut paths; their n_objects is the
-- evidence for the crosswalk status of those rows.
-- ddbObject.publisher is listed even at 0 although it has no crosswalk row: it is the counterpart of
-- the EDM key dcPublisher (DDB-platform `CORTEX-09 dcPublisher key`).
WITH totals AS (
    SELECT sector, count(*) AS n_objects_sector FROM objects GROUP BY ALL
),
filled AS (
    SELECT sector, unnest(ddbobject_filled) AS field, obj_id FROM objects
)
SELECT t.sector, f.field,
       ('ddbObject.' || f.field) IN (SELECT path_key FROM crosswalk) AS in_crosswalk,
       count(DISTINCT f.obj_id) AS n_objects,
       t.n_objects_sector
FROM totals t
JOIN filled f USING (sector)
GROUP BY ALL
UNION ALL
SELECT t.sector, replace(c.path_key, 'ddbObject.', '') AS field,
       c.path_key IN (SELECT path_key FROM crosswalk) AS in_crosswalk,
       0 AS n_objects, t.n_objects_sector
FROM totals t
CROSS JOIN (SELECT path_key FROM crosswalk WHERE path_key LIKE 'ddbObject.%'
            UNION SELECT 'ddbObject.publisher') c
WHERE NOT EXISTS (
    SELECT 1 FROM filled f WHERE f.sector = t.sector AND 'ddbObject.' || f.field = c.path_key
)
ORDER BY sector, in_crosswalk DESC, n_objects DESC, field
