-- digitisation_ispartof_values: top 100 literal ProvidedCHO isPartOf values per sector, with records and the share of
-- Value = trimmed literal. Companion of digitisation_coverage_signals.
-- Run with --root data/analysis.
WITH ipo AS (
    SELECT DISTINCT sector::INTEGER AS sector, obj_id, trim(label) AS ispartof_value
    FROM statements WHERE class = 'ProvidedCHO' AND property = 'isPartOf' AND value_kind = 'literal'
      AND nullif(trim(label), '') IS NOT NULL
),
wr AS (
    SELECT obj_id, count(DISTINCT node_uri) AS n_wr FROM statements WHERE class = 'WebResource' GROUP BY obj_id
),
agg AS (
    SELECT i.sector, i.ispartof_value, count(*) AS n_records,
           count_if(coalesce(w.n_wr, 0) > 1) AS n_wr_gt1, count_if(coalesce(w.n_wr, 0) > 10) AS n_wr_gt10,
           median(coalesce(w.n_wr, 0)) AS median_wr, arg_min(i.obj_id, hash(i.obj_id)) AS example_obj_id
    FROM ipo i LEFT JOIN wr w USING (obj_id) GROUP BY ALL
)
SELECT sector, l.sector_label, rank, ispartof_value, n_records, n_wr_gt1,
       round(100.0 * n_wr_gt1 / n_records, 2) AS pct_wr_gt1, round(100.0 * n_wr_gt10 / n_records, 2) AS pct_wr_gt10,
       median_wr, example_obj_id
FROM (SELECT *, row_number() OVER (PARTITION BY sector ORDER BY n_records DESC, ispartof_value) AS rank FROM agg)
LEFT JOIN sector_labels l USING (sector)
WHERE rank <= 100
ORDER BY sector, rank;
