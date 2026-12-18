-- e1_reisebericht_type_properties: which ProvidedCHO properties carry the GND concept "Reisebericht" (4076645-7,
-- http or https), and how many records each.
-- revision 2) tested dc:type only and found 30 records; the graph/mocho query found the concept
-- under edm:hasType on 123 records with a 16xx year. One row per property x value_kind; all_records = records with
-- the concept under any property (the denominator).
WITH r AS (
    SELECT DISTINCT sector, obj_id, property, value_kind
    FROM statements
    WHERE class = 'ProvidedCHO'
      AND (target_uri = 'http://d-nb.info/gnd/4076645-7' OR target_uri = 'https://d-nb.info/gnd/4076645-7')
)
SELECT property, value_kind,
       count(DISTINCT sector || '/' || obj_id)                       AS records,
       (SELECT count(DISTINCT sector || '/' || obj_id) FROM r)       AS all_records
FROM r
GROUP BY property, value_kind
ORDER BY records DESC, property;
