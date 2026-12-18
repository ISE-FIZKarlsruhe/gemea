-- rights_property_by_node: which property carries the rights statement in DDB-EDM, and on which node, per sector
-- (2026-12-14). Run with --root data/analysis.
-- Properties: every statements property whose name contains "right" or "license" (only edmRights = edm:rights and
-- dcTermsRights = dcterms:rights occur; dc:rights, key "rights", does not). Transform mapping:
-- scripts/transform/constants.py _DDBEDM_PROP (edmRights -> edm:rights, dcTermsRights -> dcterms:rights).
-- Rows per sector (NULL = all) x class x property: values, records, share of the sector's objects; plus per sector x
-- class 'both' = records with both properties on that class, 'same_uri' = records where an edmRights and a
-- dcTermsRights value of that class are the same IRI, and the top value (rights URI) with its records.
WITH r AS (
    SELECT sector::VARCHAR AS sector, obj_id, class, property, target_uri
    FROM statements WHERE regexp_matches(lower(property), 'right|license')
),
tot AS (
    SELECT sector::VARCHAR AS sector, count(*) AS n FROM objects GROUP BY sector
    UNION ALL SELECT NULL, count(*) FROM objects
),
per AS (
    SELECT sector, class, property, count(*) AS n_values, count(DISTINCT obj_id) AS n_records
    FROM r GROUP BY GROUPING SETS ((sector, class, property), (class, property))
),
recp AS (
    SELECT sector, obj_id, class, bool_or(property = 'edmRights') AS e, bool_or(property = 'dcTermsRights') AS d
    FROM r GROUP BY sector, obj_id, class
),
same AS (
    SELECT DISTINCT a.sector, a.obj_id, a.class
    FROM r a JOIN r b ON a.obj_id = b.obj_id AND a.class = b.class AND a.target_uri = b.target_uri
    WHERE a.property = 'edmRights' AND b.property = 'dcTermsRights'
),
both_ AS (
    SELECT p.sector, p.class, count(*) FILTER (WHERE e AND d) AS n_both, count(*) FILTER (WHERE e AND NOT d) AS n_edm_only,
           count(*) FILTER (WHERE d AND NOT e) AS n_dct_only
    FROM recp p GROUP BY GROUPING SETS ((p.sector, p.class), (p.class))
),
same_n AS (
    SELECT sector, class, count(*) AS n_same FROM same GROUP BY GROUPING SETS ((sector, class), (class))
)
SELECT p.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = p.sector), 'All') AS sector_label,
       p.class, p.property, p.n_values, p.n_records,
       round(100.0 * p.n_records / t.n, 2) AS pct_of_objects,
       b.n_both AS class_records_both, b.n_edm_only AS class_records_edm_only, b.n_dct_only AS class_records_dct_only,
       s.n_same AS class_records_same_uri
FROM per p
JOIN tot t ON t.sector IS NOT DISTINCT FROM p.sector
LEFT JOIN both_ b ON b.sector IS NOT DISTINCT FROM p.sector AND b.class = p.class
LEFT JOIN same_n s ON s.sector IS NOT DISTINCT FROM p.sector AND s.class = p.class
ORDER BY p.sector::BIGINT NULLS FIRST, p.class, p.property;
