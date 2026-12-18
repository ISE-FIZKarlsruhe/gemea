-- cortex03_dcterm_subject_total: CORTEX-03 dcTermSubject typo over all sectors: ProvidedCHO records with values
-- under the misspelt key dcTermSubject, how many also carry the correct key dcTermsSubject, and how many carry
-- only the misspelt one; per sector and in total (sector 0), with all records as denominator.
-- Complements ddb_issue_counts.sql (per sector and mapping version, old code DDBP-03, no corpus total).
-- Run from the gemea folder with --root data/analysis.
WITH keys AS (
    SELECT sector::INTEGER AS sector, obj_id,
           bool_or(property = 'dcTermSubject') AS has_typo,
           bool_or(property = 'dcTermsSubject') AS has_correct
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('dcTermSubject', 'dcTermsSubject')
    GROUP BY ALL
),
per AS (
    SELECT sector, count(*) FILTER (WHERE has_typo) AS n_typo,
           count(*) FILTER (WHERE has_typo AND has_correct) AS n_typo_and_correct,
           count(*) FILTER (WHERE has_typo AND NOT has_correct) AS n_typo_only
    FROM keys GROUP BY sector
    UNION ALL
    SELECT 0, count(*) FILTER (WHERE has_typo), count(*) FILTER (WHERE has_typo AND has_correct),
           count(*) FILTER (WHERE has_typo AND NOT has_correct)
    FROM keys
),
size AS (
    SELECT sector::INTEGER AS sector, count(*) AS n_records FROM objects GROUP BY ALL
    UNION ALL SELECT 0, count(*) FROM objects
)
SELECT s.sector, coalesce(l.sector_label, 'All sectors') AS sector_label,
       coalesce(p.n_typo, 0) AS n_records_typo, coalesce(p.n_typo_and_correct, 0) AS n_records_typo_and_correct,
       coalesce(p.n_typo_only, 0) AS n_records_typo_only, s.n_records,
       round(100.0 * coalesce(p.n_typo, 0) / s.n_records, 2) AS pct_records_typo
FROM size s
LEFT JOIN per p USING (sector)
LEFT JOIN sector_labels l USING (sector)
ORDER BY s.sector
