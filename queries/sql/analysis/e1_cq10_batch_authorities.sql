-- e1_cq10_batch_authorities: candidate records, IRIs, labels and language tags for the E1 batch 3 queries (CQ10, the
-- ArCo CQs) on graph/ddbedm. One row per term x class x property x
-- value_kind x target_uri x label x lang: records, with one example record id.
-- Titles name the objects of the reviewer questions; subjects, materials, types, places and event types the rest.
WITH tagged AS (
    SELECT sector, obj_id, class, property, value_kind, target_uri, label, coalesce(lang, '') AS lang,
        CASE
            WHEN class = 'ProvidedCHO' AND property IN ('title', 'alternative') THEN
                CASE
                    WHEN label ILIKE '%pelzrock%' OR (label ILIKE '%selbstbildnis%' AND label ILIKE '%dürer%') THEN 'title Dürer self-portrait'
                    WHEN label ILIKE 'Faust (1925/1926)%'                                   THEN 'title Faust 1925/1926'
                    WHEN label ILIKE '%eherne zeitalter%'                                  THEN 'title Das eherne Zeitalter'
                    WHEN label ILIKE '%jungbrunnen%'                                       THEN 'title Jungbrunnen'
                    WHEN label ILIKE 'Faust%Tragödie erster Teil%'                         THEN 'title Faust erster Teil'
                    WHEN label ILIKE '%delacroix%' AND label ILIKE '%faust%'               THEN 'title Delacroix Faust'
                    WHEN label ILIKE '%juwelen%' OR label ILIKE '%bijoux%'                 THEN 'title Jewel Song'
                    WHEN label ILIKE '%makart%' OR label ILIKE '%faust und gretchen%'      THEN 'title Makart / Faust und Gretchen'
                    WHEN label ILIKE '%pergamon%'                                          THEN 'title Pergamon'
                    WHEN label ILIKE '%asamkirche%' OR label ILIKE '%asam-kirche%'         THEN 'title Asamkirche'
                    WHEN label ILIKE '%hindenburg%' AND (label ILIKE '%lakehurst%' OR label ILIKE '%luftschiff%'
                         OR label ILIKE '%LZ 129%' OR label ILIKE '%katastrophe%' OR label ILIKE '%unglück%') THEN 'title Hindenburg disaster'
                END
            WHEN class = 'ProvidedCHO' AND property IN ('dcTermsSubject', 'dcSubject') THEN
                CASE
                    WHEN label ILIKE 'Brandenburger Tor%'                                  THEN 'subject Brandenburger Tor'
                    WHEN label ILIKE '%Hindenburg%' AND (label ILIKE '%Luftschiff%' OR label ILIKE '%LZ 129%'
                         OR label ILIKE '%Lakehurst%')                                     THEN 'subject Hindenburg airship'
                    WHEN label ILIKE '%Asamkirche%' OR label ILIKE 'St. Johann Nepomuk (München)%' THEN 'subject Asamkirche'
                    WHEN label ILIKE '%Pergamon%'                                          THEN 'subject Pergamon'
                    WHEN label ILIKE '%mündliche Überlieferung%' OR label ILIKE 'Oral History%'
                         OR label ILIKE '%Zeitzeugen%'                                     THEN 'subject oral source'
                END
            WHEN class = 'ProvidedCHO' AND property IN ('medium', 'format', 'dcType', 'hasType')
                 AND (label IN ('Ton', 'Lehm', 'Tonerde', 'Ton, gebrannt', 'Ton (Material)', 'clay')
                      OR label ILIKE 'Ton (%' OR label ILIKE 'Ton, %')                     THEN 'material clay'
            WHEN class = 'ProvidedCHO' AND property IN ('dcType', 'hasType')
                 AND (label ILIKE 'Kirche' OR label ILIKE 'Kirchengebäude' OR label ILIKE 'Kirchenbau'
                      OR label ILIKE 'Kirche (Bauwerk)' OR label ILIKE 'Pfarrkirche')       THEN 'type church'
            WHEN class = 'ProvidedCHO' AND property IN ('dcType', 'hasType')
                 AND target_uri IN ('http://vocab.getty.edu/aat/300041620')                THEN 'type musical instrument'
            WHEN class IN ('ProvidedCHO', 'Event') AND property IN ('spatial', 'currentLocation', 'dcTermsSubject',
                 'dcSubject', 'happenedAt') AND label IN ('Bayern', 'Bavaria', 'Freistaat Bayern') THEN 'place Bavaria'
            WHEN class = 'Event' AND property = 'hasType'
                 AND target_uri IN ('http://terminology.lido-schema.org/lido00878',
                                    'http://terminology.lido-schema.org/lido00001',
                                    'http://terminology.lido-schema.org/eventType/acquisition',
                                    'http://terminology.lido-schema.org/lido00005',
                                    'http://terminology.lido-schema.org/eventType/transfer_of_custody',
                                    'http://terminology.lido-schema.org/lido00227',
                                    'http://terminology.lido-schema.org/lido01151',
                                    'http://terminology.lido-schema.org/lido01184',
                                    'http://terminology.lido-schema.org/lido00996',
                                    'http://terminology.lido-schema.org/lido00002',
                                    'http://terminology.lido-schema.org/eventType/finding') THEN 'event type dedication/provenance/finding'
            WHEN class = 'ProvidedCHO' AND property IN ('contributor', 'creator')
                 AND (label ILIKE '%widmungsempf%' OR label ILIKE '%widmungsträger%' OR label ILIKE '%dedicatee%') THEN 'agent dedicatee role'
            WHEN class = 'ProvidedCHO' AND property = 'isPartOf' AND sector = 6
                 AND label = 'Modellsammlung/Architekturmodelle'                           THEN 'collection Modellsammlung'
        END AS term
    FROM statements
    WHERE class IN ('ProvidedCHO', 'Event')
)
SELECT term, class, property, value_kind, target_uri, label, lang,
       count(DISTINCT sector || '/' || obj_id) AS records,
       min(sector || '/' || obj_id)            AS example_record
FROM tagged
WHERE term IS NOT NULL
GROUP BY term, class, property, value_kind, target_uri, label, lang
ORDER BY term, records DESC;
