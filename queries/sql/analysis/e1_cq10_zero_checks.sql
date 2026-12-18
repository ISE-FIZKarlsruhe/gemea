-- e1_cq10_zero_checks: explains three E1 batch 3 results on graph/ddbedm.
-- CQ10-0020: the archive records titled 'Faust Der Tragödie erster Teil' / '... der ...': how many have isPartOf,
--   and of which value kind. CQ10-0035: records typed Kirche (AAT 300007466, GND 4030702-5 / 4073436-5, literal)
--   that name Bayern in spatial / currentLocation / subject. CQ10-0013: event types of the records titled
--   'Der Jungbrunnen' / '[Der Jungbrunnen; The fountain of youth]'. One row per check x value.
WITH faust AS (
    SELECT DISTINCT sector, obj_id FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'title'
      AND label IN ('Faust Der Tragödie erster Teil', 'Faust der Tragödie erster Teil')
),
church AS (
    SELECT DISTINCT sector, obj_id FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('dcType', 'hasType')
      AND (target_uri IN ('http://vocab.getty.edu/aat/300007466', 'http://d-nb.info/gnd/4030702-5',
                          'https://d-nb.info/gnd/4030702-5', 'http://d-nb.info/gnd/4073436-5',
                          'https://d-nb.info/gnd/4073436-5') OR (value_kind = 'literal' AND label = 'Kirche'))
),
jung AS (
    SELECT DISTINCT sector, obj_id FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'title'
      AND label IN ('Der Jungbrunnen', '[Der Jungbrunnen; The fountain of youth]')
)
SELECT 'CQ10-0020 faust records' AS checked, '' AS value, count(*) AS records FROM faust
UNION ALL
SELECT 'CQ10-0020 isPartOf', s.value_kind, count(DISTINCT s.sector || '/' || s.obj_id)
FROM statements s JOIN faust USING (sector, obj_id)
WHERE s.class = 'ProvidedCHO' AND s.property = 'isPartOf' GROUP BY s.value_kind
UNION ALL
SELECT 'CQ10-0020 hierarchy_type', o.hierarchy_type, count(*)
FROM objects o JOIN faust USING (sector, obj_id) GROUP BY o.hierarchy_type
UNION ALL
SELECT 'CQ10-0035 church records', '', count(*) FROM church
UNION ALL
SELECT 'CQ10-0035 church with Bayern', s.property, count(DISTINCT s.sector || '/' || s.obj_id)
FROM statements s JOIN church USING (sector, obj_id)
WHERE s.class = 'ProvidedCHO' AND s.property IN ('spatial', 'currentLocation', 'dcTermsSubject', 'dcSubject')
  AND s.label IN ('Bayern', 'Bavaria', 'Freistaat Bayern') GROUP BY s.property
UNION ALL
SELECT 'CQ10-0035 church by sector', CAST(sector AS VARCHAR), count(*) FROM church GROUP BY sector
UNION ALL
SELECT 'CQ10-0013 jungbrunnen event type', coalesce(s.target_uri, '(none)'), count(DISTINCT s.sector || '/' || s.obj_id)
FROM jung LEFT JOIN statements s ON s.sector = jung.sector AND s.obj_id = jung.obj_id
     AND s.class = 'Event' AND s.property = 'hasType'
GROUP BY s.target_uri
ORDER BY checked, value;
