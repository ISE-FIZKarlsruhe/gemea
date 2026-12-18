-- e1_cq10_batch_objects: second lookup for the E1 batch 3 queries, for objects that the label
-- patterns of e1_cq10_batch_authorities did not single out: records by Gounod with a Jewel Song title, records by
-- Makart with Faust / Gretchen in the title, Delacroix records with Faust, and Place nodes labelled Pergamon with
-- their properties. One row per term x property x value: records and an example record.
WITH agents AS (
    SELECT DISTINCT sector, obj_id,
        CASE WHEN label ILIKE '%Gounod%' THEN 'Gounod'
             WHEN label ILIKE '%Makart%' THEN 'Makart'
             WHEN label ILIKE '%Delacroix%' THEN 'Delacroix' END AS who,
        target_uri
    FROM statements
    WHERE class IN ('ProvidedCHO', 'Event') AND property IN ('creator', 'contributor', 'P11_had_participant')
      AND (label ILIKE '%Gounod%' OR label ILIKE '%Makart%' OR label ILIKE '%Delacroix, Eug%' OR label ILIKE 'Eugène Delacroix%')
),
titles AS (
    SELECT sector, obj_id, label, coalesce(lang, '') AS lang
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('title', 'alternative')
),
hits AS (
    SELECT 'object ' || a.who AS term, 'title' AS property, t.label AS value, t.lang, a.target_uri, t.sector, t.obj_id
    FROM agents a JOIN titles t USING (sector, obj_id)
    WHERE (a.who = 'Gounod' AND (t.label ILIKE '%juwel%' OR t.label ILIKE '%bijoux%' OR t.label ILIKE '%je ris%'
                                 OR t.label ILIKE '%schmuck%'))
       OR (a.who IN ('Makart', 'Delacroix') AND (t.label ILIKE '%faust%' OR t.label ILIKE '%gretchen%'))
    UNION ALL
    SELECT 'place Pergamon', s.property, coalesce(s.label, s.target_uri), coalesce(s.lang, ''), s.node_uri, s.sector, s.obj_id
    FROM statements s
    WHERE s.class = 'Place' AND s.node_uri IN (
        SELECT DISTINCT node_uri FROM statements WHERE class = 'Place' AND property = 'prefLabel' AND label ILIKE 'Pergamon%')
)
SELECT term, property, value, lang, target_uri,
       count(DISTINCT sector || '/' || obj_id) AS records,
       min(sector || '/' || obj_id)            AS example_record
FROM hits
GROUP BY term, property, value, lang, target_uri
ORDER BY term, records DESC
LIMIT 300;
