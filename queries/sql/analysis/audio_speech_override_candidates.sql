-- audio_speech_override_candidates: mt001 (Audio) records that the transform types mo:MusicalManifestation (a dc:type
-- of group A in config/transform/audio_type2class.json, sectors whose mt001 row has use_htype False: 3, 4, 5, 7) and
-- whose ProvidedCHO subject label (dcSubject or dcTermsSubject) holds a term of the cls-D37 starting list as a whole
-- word, case-insensitive: Sprechplatte, Rede, Predigt, Lesung, Hörspiel, Rezitation, Sprachaufnahme.
-- For GeMeA sprint-01 draft 33 (gemea #36). Group A is read from the JSON; a sector-specific entry (key "sector")
-- applies to its sector only. One row per sector and matched term, plus a per-sector total row (term '(any)').
-- Columns: sector, term, n_records, n_group_a_records (all group-A records of the sector), example_obj_id.
WITH cfg AS (
    SELECT content::JSON AS j FROM read_text('config/transform/audio_type2class.json')
),
group_a AS (
    SELECT k AS dc_type,
           CAST(regexp_extract(coalesce(json_extract_string(j, '$."' || k || '".sector'), ''), '([0-9]+)$', 1) AS VARCHAR) AS sector_code
    FROM cfg, unnest(json_keys(j)) AS t(k)
    WHERE k NOT IN ('_doc', 'Muster') AND json_extract_string(j, '$."' || k || '".group') = 'A'
),
audio AS (
    SELECT obj_id, sector FROM objects WHERE mediatype = 1 AND sector IN (3, 4, 5, 7)
),
a_records AS (
    SELECT DISTINCT s.obj_id, s.sector
    FROM statements s JOIN audio a USING (obj_id)
    JOIN group_a g ON g.dc_type = trim(s.label)
                  AND (g.sector_code = '' OR CAST(g.sector_code AS INTEGER) = s.sector)
    WHERE s.sector IN (3, 4, 5, 7) AND s.class = 'ProvidedCHO' AND s.property = 'dcType'
),
terms AS (
    SELECT unnest(['Sprechplatte', 'Rede', 'Predigt', 'Lesung', 'Hörspiel', 'Rezitation', 'Sprachaufnahme']) AS term
),
hits AS (
    SELECT DISTINCT r.sector, t.term, r.obj_id
    FROM statements s JOIN a_records r USING (obj_id) CROSS JOIN terms t
    WHERE s.sector IN (3, 4, 5, 7) AND s.class = 'ProvidedCHO' AND s.property IN ('dcSubject', 'dcTermsSubject')
      AND regexp_matches(lower(s.label), '(^|[^a-zäöüß])' || lower(t.term) || '($|[^a-zäöüß])')
),
totals AS (SELECT sector, count(*) AS n_a FROM a_records GROUP BY sector)
SELECT h.sector, h.term, count(DISTINCT h.obj_id) AS n_records, any_value(t.n_a) AS n_group_a_records,
       min(h.obj_id) AS example_obj_id
FROM hits h JOIN totals t USING (sector) GROUP BY h.sector, h.term
UNION ALL
SELECT h.sector, '(any)', count(DISTINCT h.obj_id), any_value(t.n_a), min(h.obj_id)
FROM hits h JOIN totals t USING (sector) GROUP BY h.sector
ORDER BY sector, term;
