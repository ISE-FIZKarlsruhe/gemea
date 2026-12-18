-- ddbedm29_literal_ispartof: ProvidedCHO isPartOf values that are text (collection or series names) instead of a link
-- to a parent record, per sector and in all (sector 0). DDBEDM-29 in the structural inventory (2026-12-17); found by
-- E1 CQ11-0003, where "Karten", "UBHD" and "Druckschriften" made unrelated records siblings.
-- Columns: records with a literal isPartOf; of these, records with no IRI or node isPartOf at all (literal only);
-- literal statements; distinct literal values (trimmed); the largest number of records sharing one literal value,
-- with that value. Run with --root data/analysis.
WITH ipo AS (
    SELECT sector::INTEGER AS sector, obj_id, value_kind, nullif(trim(label), '') AS lit
    FROM statements WHERE class = 'ProvidedCHO' AND property = 'isPartOf'
),
per_rec AS (
    SELECT sector, obj_id, bool_or(value_kind = 'literal') AS has_lit, bool_or(value_kind <> 'literal') AS has_link,
           count_if(value_kind = 'literal') AS n_lit
    FROM ipo GROUP BY ALL
),
vals AS (
    SELECT sector, lit, count(DISTINCT obj_id) AS n_records FROM ipo WHERE value_kind = 'literal' AND lit IS NOT NULL GROUP BY ALL
),
vals_all AS (
    SELECT 0 AS sector, lit, count(DISTINCT obj_id) AS n_records FROM ipo WHERE value_kind = 'literal' AND lit IS NOT NULL GROUP BY ALL
),
top AS (
    SELECT sector, count(*) AS n_distinct_values, max(n_records) AS max_records_one_value,
           arg_max(lit, n_records) AS most_shared_value
    FROM (SELECT * FROM vals UNION ALL SELECT * FROM vals_all) GROUP BY sector
),
recs AS (
    SELECT sector, count_if(has_lit) AS n_records_literal, count_if(has_lit AND NOT has_link) AS n_records_literal_only,
           sum(n_lit) AS n_literal_statements
    FROM per_rec GROUP BY ROLLUP (sector)
)
SELECT coalesce(r.sector, 0) AS sector, r.n_records_literal, r.n_records_literal_only, r.n_literal_statements,
       t.n_distinct_values, t.max_records_one_value, t.most_shared_value
FROM recs r LEFT JOIN top t ON t.sector = coalesce(r.sector, 0)
ORDER BY sector
