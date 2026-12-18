-- audio_subject_signal_by_dctype: share of audio records (objects.mediatype 1 = mt001 Audio) per sector × dc:type
-- (case-insensitive, whole word, plurals Opern, Lieder, Arien, Duette, Operetten; compounds such as Volkslied do not
-- count). Same regex as audio_music_signal_by_dctype.sql, but dcSubject only (no hasType) and all sectors, s5 included.
-- n_any_subject: records with at least one dcSubject. pct_* are of n_records.
-- dc_type: the record's dcType labels, sorted and joined with ' | '. Run with --root data/analysis.
WITH
audio AS (
    SELECT sector::INTEGER AS sector, obj_id FROM objects WHERE mediatype = 1
),
st AS (
    SELECT s.obj_id, s.property, s.label FROM statements s SEMI JOIN audio a ON a.obj_id = s.obj_id
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('dcType', 'dcSubject')
),
per_record AS (
    SELECT a.sector, a.obj_id,
           string_agg(DISTINCT st.label, ' | ' ORDER BY st.label) FILTER (WHERE st.property = 'dcType') AS dc_type,
           coalesce(bool_or(st.property = 'dcSubject'), false) AS any_subject,
           coalesce(bool_or(st.property = 'dcSubject'
                   AND regexp_matches(st.label, '(?i)\b(oper|opern|lied|lieder|arie|arien|duett|duette|operette|operetten)\b')),
                    false) AS music_subject
    FROM audio a LEFT JOIN st USING (obj_id)
    GROUP BY a.sector, a.obj_id
)
SELECT p.sector, l.sector_label, p.dc_type,
       count(*) AS n_records,
       count(*) FILTER (WHERE any_subject) AS n_any_subject,
       count(*) FILTER (WHERE music_subject) AS n_music_subject,
       round(100.0 * count(*) FILTER (WHERE any_subject) / count(*), 1) AS pct_any_subject,
       round(100.0 * count(*) FILTER (WHERE music_subject) / count(*), 1) AS pct_music_subject
FROM per_record p LEFT JOIN sector_labels l ON l.sector = p.sector
GROUP BY p.sector, l.sector_label, p.dc_type
ORDER BY p.sector, n_records DESC, p.dc_type;
