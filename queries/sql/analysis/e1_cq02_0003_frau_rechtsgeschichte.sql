-- e1_cq02_0003_frau_rechtsgeschichte: explains the zero of CQ02-0003 "women in legal history" on graph/ddbedm
--. Records with a subject labelled Rechtsgeschichte, and how many of them also carry
-- a subject Frau / Frauen, or any subject whose label contains "frau" (e.g. Frauenrecht, Frauenbewegung).
-- One row per check; records counted per sector/obj_id.
WITH subj AS (
    SELECT DISTINCT sector, obj_id, label
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('dcTermsSubject', 'dcSubject') AND label IS NOT NULL
),
r AS (SELECT DISTINCT sector, obj_id FROM subj WHERE label ILIKE '%rechtsgeschichte%')
SELECT 'subject contains rechtsgeschichte' AS checked,
       count(*) AS records
FROM r
UNION ALL
SELECT 'and subject Frau or Frauen (exact)',
       count(DISTINCT r.sector || '/' || r.obj_id)
FROM r JOIN subj s USING (sector, obj_id) WHERE s.label IN ('Frau', 'Frauen')
UNION ALL
SELECT 'and any subject containing frau',
       count(DISTINCT r.sector || '/' || r.obj_id)
FROM r JOIN subj s USING (sector, obj_id) WHERE s.label ILIKE '%frau%'
UNION ALL
SELECT 'subject containing both frau and rechtsgeschichte',
       count(DISTINCT sector || '/' || obj_id)
FROM subj WHERE label ILIKE '%frau%' AND label ILIKE '%rechtsgeschichte%';
