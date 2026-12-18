-- index_day_count_dates: records per sector whose portal index dates (view fields begin_time "Anfang", end_time "Ende",
-- usage index) are day counts instead of readable dates (CORTEX-24 day-count index dates), and how many of them have
-- no readable machine date elsewhere, i.e. no edm:TimeSpan begin. A day count n decodes to the date
-- date.fromordinal(n - 1) in Python (checked on a coin dated 1762: 643194 -> 1762-01-01, 643558 -> 1762-12-31).
WITH idx AS (
    SELECT sector, obj_id,
           min(TRY_CAST(value AS BIGINT)) FILTER (WHERE field_key = 'begin_time') AS begin_days,
           max(TRY_CAST(value AS BIGINT)) FILTER (WHERE field_key = 'end_time') AS end_days
    FROM record_fields
    WHERE block = 'view' AND field_key IN ('begin_time', 'end_time')
    GROUP BY sector, obj_id
),
ts AS (
    SELECT DISTINCT sector, obj_id
    FROM statements
    WHERE class = 'TimeSpan' AND property = 'begin'
),
rec AS (
    SELECT sector, count(*) AS n_records FROM objects GROUP BY sector
)
SELECT r.sector,
       r.n_records,
       count(i.obj_id) AS n_with_index_dates,
       round(count(i.obj_id) / r.n_records, 4) AS share_with_index_dates,
       count(i.obj_id) FILTER (WHERE t.obj_id IS NULL) AS n_index_dates_without_timespan,
       count(i.obj_id) FILTER (WHERE i.begin_days IS NULL) AS n_begin_not_numeric,
       min(i.obj_id) AS example_obj_id,
       arg_min(i.begin_days, i.obj_id) AS example_begin_days,
       arg_min(i.end_days, i.obj_id) AS example_end_days
FROM rec r
LEFT JOIN idx i ON i.sector = r.sector
LEFT JOIN ts t ON t.sector = i.sector AND t.obj_id = i.obj_id
GROUP BY r.sector, r.n_records
ORDER BY r.sector
