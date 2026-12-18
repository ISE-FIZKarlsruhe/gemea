-- s5_audio_subject_labels: the subject values of the audio records of sector 5 (Media), mediatype 1 (Audio),
-- by label and value kind, to see whether a musical work (a tune, a song) or only a genre or topic is named.
-- Companion of s5_audio_content_fields.
-- One row per label × value kind × namespace; ProvidedCHO dcSubject only (dcTermSubject and dcTermsSubject
-- repeat the same GND URIs, see s5_audio_content_fields). records: audio records carrying the label.
WITH audio AS (
    SELECT obj_id FROM objects WHERE sector = 5 AND mediatype = 1
)
SELECT s.label, s.value_kind, coalesce(s.target_ns, s.uri_base) AS namespace,
       count(DISTINCT s.obj_id) AS records,
       min(s.target_uri) AS example_uri
FROM statements s JOIN audio a USING (obj_id)
WHERE s.sector = 5 AND s.class = 'ProvidedCHO' AND s.property = 'dcSubject'
GROUP BY s.label, s.value_kind, coalesce(s.target_ns, s.uri_base)
ORDER BY records DESC, s.label
