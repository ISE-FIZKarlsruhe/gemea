-- e1_cq08_batch_authorities: candidate IRIs, labels and language tags for the E1 batch 2 queries (CQ08, the
-- with their tags). One row per term x class x property x value_kind x target_uri x label x lang: records.
-- Agents: creator / contributor / publisher of the record and event participants; subjects; types; publisher
-- literals with Leipzig; Organization properties (does graph/ddbedm hold a provider's sector?).
WITH tagged AS (
    SELECT sector, obj_id, class, property, value_kind, target_uri, label, coalesce(lang, '') AS lang,
        CASE
            WHEN class IN ('ProvidedCHO', 'Event')
                 AND property IN ('creator', 'contributor', 'dcPublisher', 'publisher', 'P11_had_participant')
                 AND (label ILIKE 'Schiller, Friedrich%' OR label ILIKE 'Friedrich Schiller%'
                      OR label ILIKE 'Schiller, Johann Christoph Friedrich%')              THEN 'agent Schiller'
            WHEN class IN ('ProvidedCHO', 'Event')
                 AND property IN ('creator', 'contributor', 'P11_had_participant')
                 AND (label ILIKE 'Goethe, Johann Wolfgang%' OR label ILIKE 'Johann Wolfgang von Goethe%') THEN 'agent Goethe'
            WHEN class IN ('ProvidedCHO', 'Event')
                 AND property IN ('creator', 'contributor', 'P11_had_participant')
                 AND (label ILIKE 'Mann, Thomas%' OR label ILIKE 'Thomas Mann%')             THEN 'agent Thomas Mann'
            WHEN class IN ('ProvidedCHO', 'Event')
                 AND property IN ('creator', 'contributor', 'P11_had_participant')
                 AND label ILIKE '%Puccini%'                                                 THEN 'agent Puccini'
            WHEN class = 'ProvidedCHO' AND property IN ('dcTermsSubject', 'dcSubject')
                 AND (label ILIKE 'Arie' OR label ILIKE 'Arien' OR label ILIKE 'Arie %' OR label ILIKE 'Opernarie%') THEN 'subject aria'
            WHEN class = 'ProvidedCHO' AND property IN ('dcTermsSubject', 'dcSubject')
                 AND label ILIKE '%tierstimme%'                                              THEN 'subject animal sounds'
            WHEN class = 'ProvidedCHO' AND property IN ('dcType', 'hasType')
                 AND (label ILIKE '%hörbuch%' OR label ILIKE '%audiobook%' OR label ILIKE '%audio book%'
                      OR label ILIKE 'Monografie' OR label ILIKE 'Monographie')              THEN 'type audio book / monograph'
            WHEN class = 'ProvidedCHO' AND property IN ('dcType', 'hasType')
                 AND (label ILIKE 'Musik%' OR label ILIKE '%Musikaufnahme%' OR label ILIKE 'Tonaufnahme%'
                      OR label ILIKE 'Schallplatte%' OR label ILIKE 'Noten%')                THEN 'type music'
            WHEN class = 'ProvidedCHO' AND property IN ('dcPublisher', 'publisher')
                 AND label ILIKE '%Leipzig%'                                                 THEN 'publisher Leipzig'
            WHEN class = 'Event' AND property = 'happenedAt'
                 AND label ILIKE 'Leipzig'                                                   THEN 'event place Leipzig'
            WHEN class = 'Organization'                                                     THEN 'organization property'
        END AS term
    FROM statements
    WHERE class IN ('ProvidedCHO', 'Event', 'Organization')
)
SELECT term, class, property, value_kind,
       CASE WHEN term = 'organization property' THEN NULL ELSE target_uri END AS target_uri,
       CASE WHEN term IN ('organization property', 'publisher Leipzig') THEN NULL ELSE label END AS label,
       CASE WHEN term = 'organization property' THEN NULL ELSE lang END AS lang,
       count(DISTINCT sector || '/' || obj_id) AS records
FROM tagged
WHERE term IS NOT NULL
GROUP BY ALL
HAVING count(DISTINCT sector || '/' || obj_id) >= 2
ORDER BY term, records DESC;
