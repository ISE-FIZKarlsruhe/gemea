-- rights_by_sector: how many records per sector carry rights information on the Aggregation, and how it is encoded.
-- Purpose: decide the "licensing" and "rights management" features of the Daga provenance profile
-- property: edmRights (edm:rights) or dcTermsRights (dcterms:rights); 'any' = either of the two.
-- value_kind as in statements: literal, ext_uri, node_ext, node_int, dangling_id; NULL on the 'any' rows.
-- namespace = target_ns, else uri_base; NULL for literals.
-- share = n_objects_with / n_objects of the sector (objects table).
-- Both keys are mapped by the transform (scripts/transform/constants.py _DDBEDM_PROP), so these values reach the graph.
WITH totals AS (
    SELECT sector, count(*) AS n_objects
    FROM objects
    GROUP BY sector
),
rights AS (
    SELECT sector, obj_id, property, value_kind, coalesce(target_ns, uri_base) AS namespace
    FROM statements
    WHERE class = 'Aggregation'
      AND property IN ('edmRights', 'dcTermsRights')
),
by_kind AS (
    SELECT sector, property, value_kind, namespace,
           count(DISTINCT obj_id) AS n_objects_with, count(*) AS n_values
    FROM rights
    GROUP BY ALL
),
any_rights AS (
    SELECT sector, 'any' AS property, NULL AS value_kind, NULL AS namespace,
           count(DISTINCT obj_id) AS n_objects_with, count(*) AS n_values
    FROM rights
    GROUP BY sector
)
SELECT r.sector, l.sector_label, r.property, r.value_kind, r.namespace,
       r.n_objects_with, r.n_values, t.n_objects,
       round(r.n_objects_with / t.n_objects, 4) AS share
FROM (SELECT * FROM by_kind UNION ALL SELECT * FROM any_rights) r
JOIN totals t USING (sector)
LEFT JOIN sector_labels l ON l.sector = r.sector
ORDER BY r.sector, r.property, r.n_objects_with DESC
