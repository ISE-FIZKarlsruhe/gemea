-- audio_hastype_lookup_review: every edm:hasType label of audio records (mediatype 1), by sector, with the group the
-- current dc:type lookup (config/transform/audio_type2class.json) gives that label, for the review of the lookup before
-- the audio dispatch reads edm:hasType instead of dc:type. Also counts records whose subject
-- has a speech term of cls-D37 (Sprechplatte, Rede, Predigt, Lesung, Hörspiel, Rezitation, Sprachaufnahme), to see
-- whether hasType alone could carry the speech override, and whether the label has an IRI target.
-- lookup_group: A/B/C, "gated" (entry without group), NULL = label not in the lookup (falls to default C).
-- Run with --root data/analysis from the gemea root.
WITH
lk AS (
    SELECT k AS label, coalesce(json_extract_string(j, '$."' || k || '".group'), 'gated') AS grp
    FROM (SELECT json AS j FROM read_json_objects('config/transform/audio_type2class.json')),
         unnest(json_keys(j)) AS t(k)
    WHERE k NOT IN ('_doc', 'Muster', 'default')
),
aud AS (
    SELECT obj_id, sector::INTEGER AS sector FROM objects WHERE mediatype = 1
),
speech AS (
    SELECT DISTINCT s.obj_id
    FROM statements s JOIN aud USING (obj_id)
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('dcSubject', 'dcTermsSubject')
      AND regexp_matches(s.label, '(Sprechplatte|Rede|Predigt|Lesung|Hörspiel|Rezitation|Sprachaufnahme)')
),
ht AS (
    SELECT s.obj_id, a.sector, trim(s.label) AS label, s.target_uri
    FROM statements s JOIN aud a USING (obj_id)
    WHERE s.class = 'ProvidedCHO' AND s.property = 'hasType' AND s.label IS NOT NULL
)
SELECT ht.sector, ht.label AS hastype_label, lk.grp AS lookup_group,
       count(DISTINCT ht.obj_id) AS n_records,
       count(DISTINCT ht.obj_id) FILTER (WHERE sp.obj_id IS NOT NULL) AS n_speech_subject,
       any_value(ht.target_uri) AS example_target,
       any_value(ht.obj_id) AS example_obj_id
FROM ht
LEFT JOIN lk ON lk.label = ht.label
LEFT JOIN speech sp ON sp.obj_id = ht.obj_id
GROUP BY ALL
ORDER BY ht.sector, n_records DESC;
