-- e1_cq02_batch_authorities: candidate IRIs and labels for the E1 batch 1 queries (CQ02-0001..0005, 0011..0020)
-- on graph/ddbedm.
-- One row per CQ term x property x target_uri (NULL for literals) x label: how many records carry it.
-- Literal-only values are kept so the query header can say how much a URI-only query misses.
-- Terms are matched by label pattern; the CSV is read by hand to pick the IRIs (picks are named in each .rq header).
WITH tagged AS (
    SELECT sector, obj_id, class, property, value_kind, target_uri, label,
        CASE
            WHEN class = 'ProvidedCHO' AND property IN ('dcTermsSubject', 'subject', 'dcSubject')
                 AND (label ILIKE 'Frau' OR label ILIKE 'Frauen' OR label ILIKE 'Rechtsgeschichte'
                      OR (label ILIKE '%frau%' AND label ILIKE '%rechtsgeschichte%'))           THEN 'CQ02-0003 women / legal history'
            WHEN class = 'ProvidedCHO' AND property IN ('dcTermsSubject', 'subject', 'dcSubject')
                 AND label ILIKE '%penicillin%'                                                   THEN 'CQ02-0004 penicillin'
            WHEN class = 'ProvidedCHO' AND property IN ('dcTermsSubject', 'subject', 'dcSubject')
                 AND (label ILIKE 'Franziskus%Assisi%' OR label ILIKE 'Franz%von Assisi%')        THEN 'CQ02-0005 Francis of Assisi'
            WHEN class = 'ProvidedCHO' AND property IN ('dcTermsSubject', 'subject', 'dcSubject')
                 AND label ILIKE 'Volkslied%'                                                     THEN 'CQ02-0011 folk song'
            WHEN class = 'ProvidedCHO' AND property IN ('dcTermsSubject', 'subject', 'dcSubject')
                 AND (label ILIKE 'Grimm, Jacob%' OR label ILIKE 'Grimm, Wilhelm%'
                      OR label ILIKE '%Brüder Grimm%' OR label ILIKE 'Grimm, Brüder%')            THEN 'CQ02-0012 Brothers Grimm'
            WHEN class = 'Agent' AND property = 'professionOrOccupation'
                 AND (label ILIKE 'Biograf%' OR label ILIKE 'Biograph%')                         THEN 'CQ02-0013 biographer occupation'
            WHEN class = 'ProvidedCHO' AND property IN ('dcTermsSubject', 'subject', 'dcSubject', 'spatial')
                 AND (label ILIKE 'München' OR label ILIKE 'Geschichte')                          THEN 'CQ02-0014 Munich / history'
            WHEN class = 'ProvidedCHO' AND property IN ('dcTermsSubject', 'subject', 'dcSubject')
                 AND (label ILIKE '%Mauerfall%' OR label ILIKE '%Maueröffnung%'
                      OR label ILIKE 'Berliner Mauer' OR label ILIKE 'Berliner Mauer (1961-1989)')   THEN 'CQ02-0015 fall of the Berlin Wall'
            WHEN class = 'ProvidedCHO' AND property IN ('dcType', 'hasType')
                 AND (label ILIKE 'Lyrik' OR label ILIKE 'Gedicht' OR label ILIKE 'Gedichte'
                      OR label ILIKE 'Gedichtsammlung')                                           THEN 'CQ02-0016 poetry type'
            WHEN class = 'ProvidedCHO' AND property IN ('dcType', 'hasType')
                 AND (label ILIKE 'Aufsatz' OR label ILIKE 'Zeitschriftenaufsatz' OR label ILIKE 'Artikel'
                      OR label ILIKE 'Originalarbeit' OR label ILIKE 'Forschungsbericht')         THEN 'CQ02-0004 paper type'
            WHEN class = 'ProvidedCHO' AND property IN ('dcTermsLanguage', 'language')
                 AND (target_uri ILIKE '%/nds' OR label ILIKE '%niederdeutsch%'
                      OR label ILIKE '%plattdeutsch%' OR label ILIKE 'nds')                       THEN 'CQ02-0019 Low German'
            WHEN class = 'Aggregation' AND property IN ('edmRights', 'dcTermsRights', 'rights')   THEN 'CQ02-0018 rights'
            WHEN class = 'Aggregation' AND property = 'dataProvider'
                 AND (label ILIKE 'Bayerische Staatsbibliothek%'
                      OR target_uri ILIKE '%PE423JPDSCU6C72BAC2PUBOHAINDRGFO%')                   THEN 'CQ02-0017 Bavarian State Library'
        END AS term
    FROM statements
    WHERE class IN ('ProvidedCHO', 'Agent', 'Aggregation')
)
SELECT term, property, value_kind, target_uri, label,
       count(DISTINCT sector || '/' || obj_id) AS records
FROM tagged
WHERE term IS NOT NULL
GROUP BY term, property, value_kind, target_uri, label
HAVING count(DISTINCT sector || '/' || obj_id) >= 3
ORDER BY term, records DESC;
