-- dedicatee_level_sample: stratified sample of 20 sector 2 (Library) dedicatee records from the per-record CSV
-- of dedicatee_level_records (run that first, from the repo root), for hand-labelling work vs. item dedication
-- Fixed hash order, so reruns pick the
-- same records. Strata (first match wins): other_eigenh (other providers, autograph word, all), other (other
-- providers, 5), hab_copy_word (HAB with a copy word, all 4), hab_dedicatory_inscription (inscription text
-- with dedicat / dedié / gewidmet / zugeeignet / consecr / d.d., 3), hab_dedicator (Dedikator agent, 3),
-- hab_recurs (title and dedicatee recur in another record, 2), hab_no_inscription (no inscription, no
-- dedicator, 2).
WITH r AS (
    SELECT * FROM read_csv_auto('data/processed/analysis/dedicatee_level_records_20261130.csv', all_varchar = true)
),
s AS (
    SELECT *,
           CASE WHEN provider_id <> '00007007' AND regexp_matches(coalesce(copy_word, ''), 'eigenh|handschrift|autograph') THEN 'other_eigenh'
                WHEN provider_id <> '00007007' THEN 'other'
                WHEN copy_word IS NOT NULL THEN 'hab_copy_word'
                WHEN regexp_matches(lower(coalesce(inscription, '')), 'dedica|dedie|dedié|gewidm|zugeeign|consecr|d\.d\.') THEN 'hab_dedicatory_inscription'
                WHEN has_dedicator = 'true' THEN 'hab_dedicator'
                WHEN recurs_same_dedicatee::INT > 0 THEN 'hab_recurs'
                WHEN has_inscription = 'false' THEN 'hab_no_inscription'
                ELSE 'hab_rest' END AS stratum
    FROM r
),
quota AS (
    SELECT * FROM (VALUES ('other_eigenh', 9), ('other', 5), ('hab_copy_word', 9), ('hab_dedicatory_inscription', 3),
                          ('hab_dedicator', 3), ('hab_recurs', 2), ('hab_no_inscription', 2)) q(stratum, n)
)
SELECT s.stratum, s.obj_id, s.ddb_link, s.provider_id, s.hierarchy_type, s.object_type, s.year, s.title,
       s.dedicatee_label, s.has_dedicator, s.has_inscription, s.inscription, s.subject_what, s.copy_word,
       s.technique_extent, s.recurs_same_dedicatee, s.other_agents
FROM s JOIN quota q USING (stratum)
QUALIFY row_number() OVER (PARTITION BY s.stratum ORDER BY hash(s.obj_id)) <= q.n
ORDER BY s.stratum, s.obj_id
