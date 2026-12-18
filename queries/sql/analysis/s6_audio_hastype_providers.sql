-- s6_audio_hastype_providers: Museum (sector 6) audio records (mediatype 1) whose edm:hasType label is not in the audio
-- lookup (config/transform/audio_type2class.json), by label and provider, with one example record (cls-D48 lookup
-- Run with --root data/analysis from the gemea root.
WITH
lk AS (
    SELECT k AS label
    FROM (SELECT json AS j FROM read_json_objects('config/transform/audio_type2class.json')),
         unnest(json_keys(j)) AS t(k)
    WHERE k NOT IN ('_doc', 'Muster', 'default')
),
ht AS (
    SELECT s.obj_id, o.provider_id, trim(s.label) AS label
    FROM statements s JOIN objects o USING (obj_id)
    WHERE o.sector = '6' AND o.mediatype = 1
      AND s.class = 'ProvidedCHO' AND s.property = 'hasType' AND s.label IS NOT NULL
)
SELECT ht.provider_id, ht.label AS hastype_label, count(DISTINCT ht.obj_id) AS n_records,
       any_value(ht.obj_id) AS example_obj_id
FROM ht ANTI JOIN lk USING (label)
GROUP BY ALL
ORDER BY n_records DESC;
