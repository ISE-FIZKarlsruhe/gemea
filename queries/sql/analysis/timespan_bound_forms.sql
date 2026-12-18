-- timespan_bound_forms: lexical forms of edm:begin and edm:end on edm:TimeSpan nodes, per sector, with one example
-- each; input for the day-level xsd:date normaliser of sprint-01 drafts 25 and 50 (cls-D64 time spans as blank
-- nodes per record, decision 2).
-- Forms, tested in this order on the trimmed value (a leading "-" = a year before year 1, ISO 8601 / EDTF):
--   all_zero       only zeros, optionally with "-" separators (0, 000000, 0000-00-00): a placeholder
--   day_zero_md    YYYY-00-00, optionally followed by a time
--   day_zero_d     YYYY-MM-00, optionally followed by a time
--   day            -YYYY-MM-DD or YYYY-MM-DD
--   day_time       a day followed by "T" and a time
--   year_month     YYYY-MM (a month above 12, e.g. 1870-72, is a year range and gets no bound)
--   year           YYYY (4 digits)
--   year_short     1 to 3 digits (e.g. "800", "-26")
--   year_long      5 or more digits
--   compact_day    YYYYMMDD (8 digits, no separator)
--   german_day     D.M.YYYY / DD.MM.YYYY
--   interval_iso   a/b where a and b are each a 4-digit year, year-month or day (ISO 8601 interval)
--   interval_short a/b where b has 1 to 3 digits (e.g. 1490/93: an abbreviated end year)
--   interval_open  /b or a/ with the other part a 4-digit year, year-month or day
--   interval       any other value holding "/"
--   edtf_qualified ends in ? ~ % or holds X / u for an unknown digit
--   empty          empty after trimming
--   other          anything else
WITH v AS (
    SELECT sector, property, trim(label) AS value
    FROM statements
    WHERE class = 'TimeSpan' AND property IN ('begin', 'end')
),
f AS (
    SELECT sector, property, value,
           CASE
               WHEN value = '' OR value IS NULL                          THEN 'empty'
               WHEN regexp_matches(value, '^[0-]+$') AND value LIKE '%0%'  THEN 'all_zero'
               WHEN regexp_matches(value, '^-?\d{4}-00-00(T.*)?$')       THEN 'day_zero_md'
               WHEN regexp_matches(value, '^-?\d{4}-\d{2}-00(T.*)?$')    THEN 'day_zero_d'
               WHEN regexp_matches(value, '^-?\d{4}-\d{2}-\d{2}$')       THEN 'day'
               WHEN regexp_matches(value, '^-?\d{4}-\d{2}-\d{2}T')       THEN 'day_time'
               WHEN regexp_matches(value, '^-?\d{4}-\d{2}$')             THEN 'year_month'
               WHEN regexp_matches(value, '^-?\d{4}$')                   THEN 'year'
               WHEN regexp_matches(value, '^-?\d{1,3}$')                 THEN 'year_short'
               WHEN regexp_matches(value, '^\d{8}$')                     THEN 'compact_day'
               WHEN regexp_matches(value, '^-?\d{5,}$')                  THEN 'year_long'
               WHEN regexp_matches(value, '^\d{1,2}\.\d{1,2}\.\d{4}$')   THEN 'german_day'
               WHEN regexp_matches(value, '^-?\d{4}(-\d{2}(-\d{2})?)?/-?\d{4}(-\d{2}(-\d{2})?)?$') THEN 'interval_iso'
               WHEN regexp_matches(value, '^-?\d{4}(-\d{2}(-\d{2})?)?/\d{1,3}$') THEN 'interval_short'
               WHEN regexp_matches(value, '^/-?\d{4}(-\d{2}(-\d{2})?)?$|^-?\d{4}(-\d{2}(-\d{2})?)?/$') THEN 'interval_open'
               WHEN value LIKE '%/%'                                     THEN 'interval'
               WHEN regexp_matches(value, '[?~%]$|\d[Xu]|[Xu]\d')        THEN 'edtf_qualified'
               ELSE 'other'
           END AS form
    FROM v
)
SELECT sector, property, form, count(*) AS values_n, min(value) AS example_min, max(value) AS example_max
FROM f
GROUP BY sector, property, form
ORDER BY sector, property, values_n DESC
