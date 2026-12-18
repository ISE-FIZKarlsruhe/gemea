-- e1_cq02_batch_labels: exact labels and language tags for the label branch of the E1 batch 1 queries on
-- graph/ddbedm, plus the leads that e1_cq02_batch_authorities could not give.
-- Why: most subject values for CQ02-0003/0005/0011/0012/0014/0015 are literals or record-internal concepts
-- (node_int), not authority IRIs (e1_cq02_batch_authorities_20261211.csv); the KG keeps them as dc:subject literals
-- or as minted concept IRIs with a label, so the query matches them by exact label, and the language tag must match.
-- Also: CQ02-0013 has no occupation on Agent nodes (Agent carries only prefLabel, wasPresentAt, type, isPartOf),
-- so biographers are looked for as subject labels; CQ02-0001 needs the costume collections (isPartOf, titles).
WITH tagged AS (
    SELECT sector, obj_id, class, property, value_kind, target_uri, label, lang,
        CASE
            WHEN class = 'ProvidedCHO' AND property IN ('dcTermsSubject', 'dcSubject', 'spatial')
                 AND label IN ('Frau', 'Frauen', 'Rechtsgeschichte', 'Penicillin', 'Penicilline',
                               'Franz von Assisi (Heiliger)', 'Franz, von Assisi, Heiliger',
                               'Franz (von Assisi, Heiliger)', 'Franz von Assisi <Heiliger>',
                               'Volkslied', 'Volkslied < deutsch >',
                               'Grimm, Jacob', 'Grimm, Wilhelm', 'Brüder Grimm', 'Gebrüder Grimm',
                               'München', 'Geschichte', 'Mauerfall', 'Maueröffnung')        THEN 'exact subject label'
            WHEN class = 'ProvidedCHO' AND property IN ('dcTermsSubject', 'dcSubject')
                 AND (label ILIKE 'Biograf%' OR label ILIKE 'Biograph%')                   THEN 'CQ02-0013 biographer subject'
            WHEN class = 'ProvidedCHO' AND property = 'isPartOf'
                 AND label ILIKE '%kostüm%'                                                 THEN 'CQ02-0001 costume isPartOf'
            WHEN class = 'ProvidedCHO' AND property = 'title'
                 AND (label ILIKE '%kostümsammlung%' OR label ILIKE '%trachtensammlung%'
                      OR label ILIKE '%kostüm%nachlass%')                                   THEN 'CQ02-0001 costume title'
        END AS term
    FROM statements
    WHERE class = 'ProvidedCHO'
)
SELECT term, property, value_kind, label, lang,
       CASE WHEN value_kind IN ('node_ext', 'ext_uri') THEN target_uri END AS target_uri,
       count(DISTINCT sector || '/' || obj_id) AS records
FROM tagged
WHERE term IS NOT NULL
GROUP BY ALL
HAVING count(DISTINCT sector || '/' || obj_id) >= 2
ORDER BY term, label, records DESC;
