-- e1_cq11_batch_authorities: lookups for the E1 batch 4 queries (CQ11, the ArDO CQs) on graph/ddbedm.
-- Titles of the reviewer questions' objects (Clementine Schuch-Proska's portrait photo, the Paralipomena manuscript),
-- subjects naming Gounod's Faust opera, and the record-to-record link properties per sector (relation, isRelatedTo,
-- references, hasVersion …) that CQ11-0003 / 0004 could use. One row per term x property x value_kind x
-- target_uri x label x lang: records, with an example record.
WITH tagged AS (
    SELECT sector, obj_id, class, property, value_kind, target_uri, label, coalesce(lang, '') AS lang,
        CASE
            WHEN property IN ('title', 'alternative') AND label ILIKE '%schuch-proska%'          THEN 'title Schuch-Proska'
            WHEN property IN ('title', 'alternative') AND label ILIKE '%paralipomen%'
                 AND label ILIKE '%faust%'                                                         THEN 'title Paralipomena'
            WHEN property IN ('dcTermsSubject', 'dcSubject')
                 AND (label ILIKE '%gounod%' OR label ILIKE 'Faust <Oper>%' OR label ILIKE 'Faust (Oper%'
                      OR label ILIKE 'Margarethe (Oper%' OR label ILIKE 'Margarete (Oper%')        THEN 'subject Gounod Faust'
            WHEN property IN ('relation', 'isRelatedTo', 'references', 'isReferencedBy', 'hasVersion',
                              'isVersionOf', 'hasFormat', 'isFormatOf', 'source')
                 AND sector = 1                                                                    THEN 'link property (archive)'
        END AS term
    FROM statements
    WHERE class = 'ProvidedCHO'
)
SELECT term, property, value_kind,
       CASE WHEN term = 'link property (archive)' THEN NULL ELSE target_uri END AS target_uri,
       CASE WHEN term = 'link property (archive)' THEN NULL ELSE label END AS label,
       CASE WHEN term = 'link property (archive)' THEN NULL ELSE lang END AS lang,
       count(DISTINCT sector || '/' || obj_id) AS records,
       min(sector || '/' || obj_id)            AS example_record
FROM tagged
WHERE term IS NOT NULL
GROUP BY ALL
ORDER BY term, records DESC;
