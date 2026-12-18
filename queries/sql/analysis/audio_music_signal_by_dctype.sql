-- (objects.mediatype 1 = mt001 Audio) with each signal:
--   n_music_subject   a ProvidedCHO dcSubject or hasType label with the word Oper, Lied, Arie, Duett or Operette
--                     (case-insensitive, whole word, plural forms included: Opern, Lieder, Arien, Duette,
--                     Operetten; compounds such as Volkslied do not count). dcSubject only: dcTermSubject and
--                     dcTermsSubject repeat it (s5_audio_content_fields).
--   n_composer_agent  a ProvidedCHO creator or contributor label containing "Komponist" (also "(KomponistIn)")
--   n_speech_marker   a ProvidedCHO dcType, hasType, dcSubject or title label containing Sprechplatte, Sprechbrief,
--                     Interview, Vortrag or Lesung (substring: Biografisches Interview, Lesungen count)
-- dc_type: the record's dcType labels, sorted and joined with ' | '. Run with --root data/analysis.
WITH
audio AS (
    SELECT sector::INTEGER AS sector, obj_id FROM objects WHERE mediatype = 1 AND sector <> 5
),
st AS (
    SELECT s.obj_id, s.property, s.label FROM statements s SEMI JOIN audio a ON a.obj_id = s.obj_id
    WHERE s.class = 'ProvidedCHO'
      AND s.property IN ('dcType', 'hasType', 'dcSubject', 'title', 'creator', 'contributor')
),
per_record AS (
    SELECT obj_id,
           string_agg(DISTINCT label, ' | ' ORDER BY label) FILTER (WHERE property = 'dcType') AS dc_type,
           bool_or(property IN ('dcSubject', 'hasType')
                   AND regexp_matches(label, '(?i)\b(oper|opern|lied|lieder|arie|arien|duett|duette|operette|operetten)\b'))
               AS music_subject,
           bool_or(property IN ('creator', 'contributor') AND label ILIKE '%komponist%') AS composer_agent,
           bool_or(property IN ('dcType', 'hasType', 'dcSubject', 'title')
                   AND regexp_matches(label, '(?i)(sprechplatte|sprechbrief|interview|vortrag|lesung)'))
               AS speech_marker
    FROM st GROUP BY obj_id
)
SELECT a.sector, l.sector_label, r.dc_type, count(*) AS n_records,
       count(*) FILTER (WHERE r.music_subject) AS n_music_subject,
       count(*) FILTER (WHERE r.composer_agent) AS n_composer_agent,
       count(*) FILTER (WHERE r.speech_marker) AS n_speech_marker,
       min(a.obj_id) AS example_obj_id,
       min(a.obj_id) FILTER (WHERE r.music_subject OR r.composer_agent) AS example_music_obj_id
FROM audio a
LEFT JOIN per_record r USING (obj_id)
LEFT JOIN sector_labels l USING (sector)
GROUP BY ALL
ORDER BY a.sector, n_records DESC, r.dc_type
