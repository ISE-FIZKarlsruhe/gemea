-- e1_zauberberg_mann_roles: on records whose ProvidedCHO title contains "Zauberberg", in which role Thomas Mann
-- appears (GND 118577166, http or https, or an Agent/Concept label "Mann, Thomas" / "Thomas Mann").
-- Explains E1 for CQ02-0008 ("title Der Zauberberg and creator Thomas Mann"), whose SPARQL on graph/ddbedm returned 0
--. One row per class x property x value_kind; zauberberg_records = all records with
-- such a title (the denominator). Labels of referenced nodes come from the `label` column.
WITH z AS (
    SELECT DISTINCT sector, obj_id
    FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'title' AND label ILIKE '%Zauberberg%'
)
SELECT s.class, s.property, s.value_kind,
       count(DISTINCT s.sector || '/' || s.obj_id) AS records,
       (SELECT count(*) FROM z)                   AS zauberberg_records
FROM statements s
JOIN z USING (sector, obj_id)
WHERE s.target_uri LIKE '%/gnd/118577166'
   OR s.label ILIKE '%Mann, Thomas%'
   OR s.label ILIKE 'Thomas Mann%'
GROUP BY ALL
ORDER BY records DESC
