-- Sector 3 (Monument Preservation) records by media type, with the dc:type values and one
-- title per (media type, dc:type) group; the mt007 "No digital representation" rows are the
-- check asked for by the cls-D22 amendment (mt007 → mocho:ImmovableHeritage): do they describe
-- buildings or sites?
WITH o AS (
    SELECT obj_id, mediatype, hierarchy_type FROM objects WHERE sector = 3
),
t AS (
    SELECT obj_id, string_agg(DISTINCT label, ' | ' ORDER BY label) AS dc_types
    FROM statements WHERE sector = 3 AND class = 'ProvidedCHO' AND property = 'dcType'
    GROUP BY obj_id
),
ti AS (
    SELECT obj_id, min(label) AS title
    FROM statements WHERE sector = 3 AND class = 'ProvidedCHO' AND property = 'title'
    GROUP BY obj_id
)
SELECT
    o.mediatype,
    coalesce(t.dc_types, '(none)') AS dc_types,
    count(*) AS records,
    min(o.hierarchy_type) AS example_hierarchy_type,
    min(o.obj_id) AS example_obj_id,
    min(ti.title) AS example_title
FROM o
LEFT JOIN t USING (obj_id)
LEFT JOIN ti USING (obj_id)
GROUP BY o.mediatype, dc_types
ORDER BY o.mediatype DESC, records DESC;
