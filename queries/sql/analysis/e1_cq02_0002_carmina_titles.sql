-- e1_cq02_0002_carmina_titles: exact title strings and language tags that contain "Carmina Burana" (any case), for
-- revision 2 of CQ02-0002 on graph/ddbedm. Revision 1 filtered every dc:title / dcterms:alternative by substring
-- and timed out twice; revision 2 matches these exact literals instead.
-- One row per property x label x lang: records carrying it.
SELECT property, label, coalesce(lang, '') AS lang,
       count(DISTINCT sector || '/' || obj_id) AS records
FROM statements
WHERE class = 'ProvidedCHO'
  AND property IN ('title', 'alternative')
  AND label ILIKE '%carmina burana%'
GROUP BY ALL
ORDER BY records DESC, label;
