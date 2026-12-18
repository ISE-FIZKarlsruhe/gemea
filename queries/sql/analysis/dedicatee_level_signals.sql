-- dedicatee_level_signals: per provider group, how many sector 2 (Library) dedicatee records carry each signal
-- that separates a dedication of the work (rdaw:P10069 "has dedicatee agent of work") from one of the copy
-- (rdai:P40025 "has dedicatee agent of item"). Reads the per-record CSV of dedicatee_level_records (run that
-- first, from the repo root); signals are defined in its header. One row per group × signal; n_dedicatee_records
-- is the denominator. group: HAB Wolfenbüttel VKK LIDO prints (provider 00007007) vs. other providers.
WITH r AS (
    SELECT *, CASE WHEN provider_id = '00007007' THEN 'HAB VKK LIDO prints (00007007)' ELSE 'other providers (METS/MODS, MARC)' END AS grp
    FROM read_csv_auto('data/processed/analysis/dedicatee_level_records_20261130.csv', all_varchar = true)
),
flags AS (
    SELECT grp, obj_id, unnest([
        {'signal': 'all dedicatee records', 'hit': true},
        {'signal': 'has other agents (author, engraver, publisher ...)', 'hit': coalesce(n_other_agents::INT, 0) > 0},
        {'signal': 'has dedicator agent (Dedikator)', 'hit': has_dedicator = 'true'},
        {'signal': 'has inscription field (Beschriftung)', 'hit': has_inscription = 'true'},
        {'signal': 'subject (Bezug was) = Widmung', 'hit': subject_widmung = 'true'},
        {'signal': 'publication statement or printing technique (printed edition)', 'hit': regexp_matches(coalesce(lower(technique_extent), '') || ' ' || coalesce(lower(date_text), ''), 'radierung|kupferstich|holzschnitt|stich|lithograph|druck|mezzotint|aquatinta| : |[0-9]+ s\b|bl\.')},
        {'signal': 'copy word in title or display text (any)', 'hit': copy_word IS NOT NULL},
        {'signal': 'copy word = eigenh. / handschriftl. / autograph', 'hit': regexp_matches(coalesce(copy_word, ''), 'eigenh|handschrift|autograph')},
        {'signal': 'copy word = widmungsexemplar / provenienz / exlibris / stempel / geschenk', 'hit': regexp_matches(coalesce(copy_word, ''), 'widmungsexemplar|provenienz|exlibris|ex libris|stempel|geschenk')},
        {'signal': 'digitised print note (Electronic reproduction)', 'hit': digitised_print_note = 'true'},
        {'signal': 'title recurs in another DDB record', 'hit': coalesce(title_recurs::INT, 0) > 0},
        {'signal': 'title recurs with the same dedicatee in another DDB record', 'hit': coalesce(recurs_same_dedicatee::INT, 0) > 0},
        {'signal': 'same title and dedicatee in a sector 6 (Museum) record', 'hit': coalesce(recur_sectors, '') LIKE '%6%'}
    ]) AS f
    FROM r
)
SELECT grp AS provider_group, f.signal,
       count(DISTINCT obj_id) FILTER (WHERE f.hit) AS n_records,
       count(DISTINCT obj_id) AS n_dedicatee_records,
       round(100.0 * count(DISTINCT obj_id) FILTER (WHERE f.hit) / count(DISTINCT obj_id), 1) AS pct
FROM flags
GROUP BY ALL
ORDER BY provider_group, n_records DESC
