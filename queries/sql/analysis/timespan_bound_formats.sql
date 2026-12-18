-- timespan_bound_formats: formats of DDB-EDM TimeSpan begin / end literals (statements, class TimeSpan,
-- Run with --root data/analysis. Values are classified as stored (no trimming; a blank makes it 'other').
-- Classes, first match wins:
--   iso_interval    contains "/"
--   signed_year     "-" followed by a digit (BC / signed year, any length or precision; "-", "--", "- 1971" are other)
--   full_date       YYYY-MM-DD (pattern only: invalid days/months such as "2000-07-00", "1912-23-05" count here)
--   year_month      YYYY-MM with month 01-12 ("1870-72", "1936-37" are year ranges and count as other)
--   year4           YYYY
--   short_year      1-3 digits
--   other           anything else (e.g. "um 1832", "01.05.1832", "[1922]", "17991215")
-- values = statements; records = distinct obj_id; examples = 3 distinct values (lowest hash).
-- pct_of_field = share of the sector's values of that field. sector grouped as text (DuckDB aggregate error).
WITH v AS (
    SELECT sector::VARCHAR AS sector, obj_id, property AS field, label AS val,
           CASE WHEN contains(label, '/') THEN 'iso_interval'
                WHEN regexp_matches(label, '^-\d') THEN 'signed_year'
                WHEN regexp_matches(label, '^\d{4}-\d{2}-\d{2}$') THEN 'full_date'
                WHEN regexp_matches(label, '^\d{4}-(0[1-9]|1[0-2])$') THEN 'year_month'
                WHEN regexp_matches(label, '^\d{4}$') THEN 'year4'
                WHEN regexp_matches(label, '^\d{1,3}$') THEN 'short_year'
                ELSE 'other' END AS format_class
    FROM statements
    WHERE class = 'TimeSpan' AND property IN ('begin', 'end') AND label IS NOT NULL
),
agg AS (
    SELECT sector, field, format_class,
           count(*) AS n_values, count(DISTINCT obj_id) AS n_records,
           list(DISTINCT val ORDER BY hash(val))[1:3] AS ex
    FROM v
    GROUP BY GROUPING SETS ((sector, field, format_class), (field, format_class))
)
SELECT a.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = a.sector), 'All') AS sector_label,
       field, format_class, n_values, n_records,
       round(100.0 * n_values / sum(n_values) OVER (PARTITION BY a.sector, field), 3) AS pct_of_field,
       array_to_string(ex, ' | ') AS examples
FROM agg a
ORDER BY a.sector::BIGINT NULLS FIRST, field, n_values DESC;
