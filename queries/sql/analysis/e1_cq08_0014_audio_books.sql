-- e1_cq08_0014_audio_books: explains the zero of CQ08-0014 "Are there audio books in the DDB?" on graph/ddbedm
--. Audio records (edm:type SOUND) with a type labelled Monografie / Hörbuch /
-- audiobook, with a title containing Hörbuch, or with a subject containing Hörbuch; one row per check.
WITH snd AS (SELECT sector, obj_id FROM objects WHERE edm_type = 'SOUND'),
s AS (
    SELECT st.sector, st.obj_id, st.property, st.label
    FROM statements st JOIN snd USING (sector, obj_id)
    WHERE st.class = 'ProvidedCHO' AND st.property IN ('dcType', 'hasType', 'title', 'dcSubject', 'dcTermsSubject')
)
SELECT 'audio records' AS checked, (SELECT count(*) FROM snd) AS records
UNION ALL SELECT 'type Monografie', count(DISTINCT sector || '/' || obj_id) FROM s
  WHERE property IN ('dcType', 'hasType') AND label ILIKE 'Monogra%'
UNION ALL SELECT 'type contains hörbuch or audiobook', count(DISTINCT sector || '/' || obj_id) FROM s
  WHERE property IN ('dcType', 'hasType') AND (label ILIKE '%hörbuch%' OR label ILIKE '%audiobook%' OR label ILIKE '%audio book%')
UNION ALL SELECT 'title contains hörbuch', count(DISTINCT sector || '/' || obj_id) FROM s
  WHERE property = 'title' AND label ILIKE '%hörbuch%'
UNION ALL SELECT 'subject contains hörbuch', count(DISTINCT sector || '/' || obj_id) FROM s
  WHERE property IN ('dcSubject', 'dcTermsSubject') AND label ILIKE '%hörbuch%';
