-- hastype_zettel_labels: what records with the edm:hasType labels of the cls-D70 playbill rule are, across
-- the full DDB corpus. Per label (Theaterzettel, Programmzettel, Zettel) and sector: records, and five
-- example records with their title, to check by eye whether a label marks a playbill (a printed notice of
-- a performance) or another kind of slip.
-- the performance pattern (cls-D70 second amendment).
WITH labelled AS (
    SELECT DISTINCT sector, obj_id, label
    FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'hasType'
      AND label IN ('Theaterzettel', 'Programmzettel', 'Zettel')
),
titled AS (
    SELECT l.label, l.sector, l.obj_id, min(t.label) AS title
    FROM labelled l
    LEFT JOIN statements t
      ON t.obj_id = l.obj_id AND t.sector = l.sector AND t.class = 'ProvidedCHO' AND t.property = 'title'
    GROUP BY ALL
)
SELECT
    label,
    sector,
    count(*) AS records,
    list(obj_id || ' | ' || coalesce(left(title, 90), '(no title)') ORDER BY hash(obj_id))[1:5] AS examples
FROM titled
GROUP BY ALL
ORDER BY label, sector
