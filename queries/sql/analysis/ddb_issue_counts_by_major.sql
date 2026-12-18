-- ddb_issue_counts_by_major: the defects of ddb_issue_counts.sql (run of 2026-11-25,
-- data/processed/analysis/ddb_issue_counts_20261125.csv) per major DDB mapping version (the part of
-- objects.mapping_version before the dot: 2, 4, 5, 6), all sectors together: affected records, all records of that
-- major version (denominator from objects, so versions without a hit count too), share. Answers in which mapping
-- versions each defect occurs. The CSV carries the codes of its run (DDBP-NN); they are mapped to the current codes
-- and labels. Run with the default --root data/analysis (same extraction as the CSV), from the gemea folder.
WITH codes(old_code, defect, label) AS (
    VALUES ('DDBP-03', 'CORTEX-03', 'dcTermSubject typo'), ('DDBP-05', 'CORTEX-05', 'concatenated URIs'),
           ('DDBP-06', 'DDBEDM-06', 'hasMet event tokens'), ('DDBP-09', 'CORTEX-09', 'dcPublisher key'),
           ('DDBP-10', 'DDBEDM-10', 'unlinked Events')
),
raw AS (
    SELECT coalesce(c.defect, r.defect) AS defect, r.* EXCLUDE (defect)
    FROM read_csv('data/processed/analysis/ddb_issue_counts_20261125.csv', header = true) r
    LEFT JOIN codes c ON c.old_code = r.defect
),
hits AS (
    SELECT defect, sector, split_part(mapping_version, '.', 1) AS major,
           sum(n_records_affected) AS n_records_affected, sum(n_values) AS n_values
    FROM raw
    WHERE mapping_version <> '(all)'
    GROUP BY ALL
),
size AS (
    SELECT coalesce(split_part(mapping_version, '.', 1), '(none)') AS major, count(*) AS n_records
    FROM objects GROUP BY ALL
),
defects AS (SELECT DISTINCT h.defect, c.label FROM hits h LEFT JOIN codes c USING (defect))
SELECT d.defect, d.label, s.major,
       coalesce(sum(h.n_records_affected), 0) AS n_records_affected,
       s.n_records,
       round(100.0 * coalesce(sum(h.n_records_affected), 0) / s.n_records, 2) AS pct_records,
       coalesce(sum(h.n_values), 0) AS n_values,
       string_agg(DISTINCT h.sector::VARCHAR, ' ' ORDER BY h.sector::VARCHAR) AS sectors
FROM defects d CROSS JOIN size s
LEFT JOIN hits h ON h.defect = d.defect AND h.major = s.major
GROUP BY d.defect, d.label, s.major, s.n_records
ORDER BY d.defect, s.major
