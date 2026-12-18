-- sequence_properties: values of the ordering properties edm:isNextInSequence and ddb:hierarchyPosition per sector ×
-- class × value kind, with record counts. Answers whether DDB records carry edm:isNextInSequence at all (a property
-- the archival SSSOM set maps to rico:directlyFollowsInSequence) next to the hierarchy position they do carry.
-- A property that never occurs returns no row; the UNION row keeps it visible with n_values = 0.
WITH seen AS (
    SELECT sector, class, property, value_kind,
           count(*) AS n_values, count(DISTINCT obj_id) AS n_records
    FROM statements
    WHERE property IN ('isNextInSequence', 'hierarchyPosition')
    GROUP BY ALL
)
SELECT * FROM seen
UNION ALL
SELECT NULL, NULL, p.property, NULL, 0, 0
FROM (VALUES ('isNextInSequence'), ('hierarchyPosition')) AS p(property)
WHERE p.property NOT IN (SELECT property FROM seen)
ORDER BY property, sector, class
