-- sammlung_in_ddbedm: does the "Sammlung" display value (flex_mus_neu_450) reach the record's DDB-EDM?
-- Match = exact string equality between the display value and a statements.label of the same record
-- (any class, any property); a collection named differently in DDB-EDM is missed, so matches are a lower bound.
-- Rows per sector: one per class × property that holds a match (match_kind = 'property'),
-- plus 'any match' and 'no match' (match_kind = 'summary', class and property NULL).
-- A record can match on several properties, so property rows do not sum to 'any match'.
WITH v AS (
    SELECT DISTINCT sector, obj_id, value
    FROM record_fields
    WHERE block = 'view' AND field_key = 'flex_mus_neu_450'
),
field_records AS (
    SELECT sector, count(DISTINCT obj_id) AS field_records FROM v GROUP BY sector
),
m AS (
    SELECT DISTINCT v.sector, v.obj_id, s.class, s.property
    FROM v
    JOIN statements s ON s.sector = v.sector AND s.obj_id = v.obj_id AND s.label = v.value
),
rows AS (
    SELECT sector, 'property' AS match_kind, class, property, count(DISTINCT obj_id) AS records
    FROM m GROUP BY sector, class, property
    UNION ALL
    SELECT sector, 'summary', NULL, 'any match', count(DISTINCT obj_id)
    FROM m GROUP BY sector
    UNION ALL
    SELECT f.sector, 'summary', NULL, 'no match', f.field_records - count(DISTINCT m.obj_id)
    FROM field_records f LEFT JOIN m USING (sector) GROUP BY f.sector, f.field_records
)
SELECT r.sector, sl.sector_label, r.match_kind, r.class, r.property, r.records,
       round(r.records / f.field_records::DOUBLE, 6) AS share_of_field_records,
       f.field_records
FROM rows r
JOIN field_records f USING (sector)
LEFT JOIN sector_labels sl USING (sector)
ORDER BY r.sector, r.match_kind DESC, r.records DESC
