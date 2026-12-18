-- century_timespan_offset: records whose date text names a century ("Anfang des 18. Jahrhunderts", "2. Hälfte 17. Jh.")
-- against their edm:TimeSpan, per sector, provider, text source and tendency (CORTEX-22 century offset in time-span).
-- Text sources: ProvidedCHO dcterms:created, and the portal display field "(wann)" (view flex_mus_neu_130).
-- Century N spans S+1 .. S+100 with S = (N-1)*100, as DenkXweb defines it ("18. Jahrhundert" = 1701-1800, knownCentury;
-- rjm2014denkxweb). The tendency (the words just before the number) narrows the expected begin year to a window
-- [S+lo-1, S+hi] within the century:
--   none 0-100; beginning (Anfang, Beginn, frühes, 1. Drittel) 0-33; end (Ende, spätes, letztes Viertel/Drittel,
--   3. Drittel) 66-100; middle (Mitte) 25-75; first_half 0-50; second_half 50-100; quarters 0-25, 25-50, 50-75, 75-100;
--   second_third 33-66; range ("17./18. Jh.", "13.-14. Jh.", "1. bis ...") is not checked.
-- status:
--   matches_tendency       begin year inside the window
--   wrong_part_of_century  begin inside the century but outside the window (e.g. "Anfang des 18. Jh." -> 1775-1799)
--   next_century           begin from S+100 on, with the span reaching past S+100 (e.g. "Anfang des 18. Jh." -> 1800-1825)
--   previous_century       begin in the century before
--   other / no_timespan / range_not_checked
-- Limits: only the first century number of a text is read; texts with v. Chr. / BC are left out; a record with several
-- TimeSpans uses the smallest begin and the largest end year.
WITH txt AS (
    SELECT sector, obj_id, 'created' AS text_source, label AS date_text
    FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'created' AND label IS NOT NULL
    UNION ALL
    SELECT sector, obj_id, 'view_wann' AS text_source, value AS date_text
    FROM record_fields
    WHERE block = 'view' AND field_key = 'flex_mus_neu_130' AND value IS NOT NULL
),
cent AS (
    SELECT sector, obj_id, text_source, date_text,
           TRY_CAST(regexp_extract(date_text, '(\d{1,2})\.\s*(Jahrhundert|Jh)', 1) AS INTEGER) AS century,
           rtrim(lower(regexp_extract(date_text, '^(.*?)\d{1,2}\.\s*(Jahrhundert|Jh)', 1))) AS prefix
    FROM txt
    WHERE regexp_matches(date_text, '\d{1,2}\.\s*(Jahrhundert|Jh)')
      AND NOT regexp_matches(date_text, 'v\.\s*Chr|vor Chr|BC')
),
tend AS (
    SELECT *,
           CASE
               WHEN regexp_matches(prefix, '(/|-|–|bis)$') THEN 'range'
               WHEN regexp_matches(prefix, '(1\.|erstes) viertel( des)?$') THEN 'quarter_1'
               WHEN regexp_matches(prefix, '(2\.|zweites) viertel( des)?$') THEN 'quarter_2'
               WHEN regexp_matches(prefix, '(3\.|drittes) viertel( des)?$') THEN 'quarter_3'
               WHEN regexp_matches(prefix, '(4\.|viertes|letztes) viertel( des)?$') THEN 'quarter_4'
               WHEN regexp_matches(prefix, '(2\.|zweites) drittel( des)?$') THEN 'second_third'
               WHEN regexp_matches(prefix, '(1\.|erste) hälfte( des)?$') THEN 'first_half'
               WHEN regexp_matches(prefix, '(2\.|zweite) hälfte( des)?$') THEN 'second_half'
               WHEN regexp_matches(prefix, '(anfang|beginn|frühe[sn]?|(1\.|erstes) drittel)( des)?$') THEN 'beginning'
               WHEN regexp_matches(prefix, '(ende|späte[sn]?|(3\.|letztes) drittel)( des)?$') THEN 'end'
               WHEN regexp_matches(prefix, 'mitte( des)?$') THEN 'middle'
               ELSE 'none'
           END AS tendency
    FROM cent
),
win AS (
    SELECT *,
           CASE tendency WHEN 'beginning' THEN 0 WHEN 'end' THEN 66 WHEN 'middle' THEN 25 WHEN 'first_half' THEN 0
                         WHEN 'second_half' THEN 50 WHEN 'quarter_1' THEN 0 WHEN 'quarter_2' THEN 25
                         WHEN 'quarter_3' THEN 50 WHEN 'quarter_4' THEN 75 WHEN 'second_third' THEN 33 ELSE 0 END AS lo,
           CASE tendency WHEN 'beginning' THEN 33 WHEN 'end' THEN 100 WHEN 'middle' THEN 75 WHEN 'first_half' THEN 50
                         WHEN 'second_half' THEN 100 WHEN 'quarter_1' THEN 25 WHEN 'quarter_2' THEN 50
                         WHEN 'quarter_3' THEN 75 WHEN 'quarter_4' THEN 100 WHEN 'second_third' THEN 66 ELSE 100 END AS hi
    FROM tend
),
per_record AS (
    SELECT sector, obj_id, text_source, min(century) AS century, min(tendency) AS tendency,
           min(lo) AS lo, min(hi) AS hi, min(date_text) AS date_text
    FROM win
    GROUP BY sector, obj_id, text_source
),
ts AS (
    SELECT sector, obj_id,
           min(TRY_CAST(regexp_extract(label, '^(-?\d{1,4})', 1) AS INTEGER)) FILTER (WHERE property = 'begin') AS begin_year,
           max(TRY_CAST(regexp_extract(label, '^(-?\d{1,4})', 1) AS INTEGER)) FILTER (WHERE property = 'end') AS end_year
    FROM statements
    WHERE class = 'TimeSpan' AND property IN ('begin', 'end')
    GROUP BY sector, obj_id
),
classified AS (
    SELECT p.sector, o.provider_id, p.text_source, p.tendency, p.obj_id, p.date_text, t.begin_year, t.end_year,
           CASE
               WHEN p.tendency = 'range' THEN 'range_not_checked'
               WHEN t.begin_year IS NULL THEN 'no_timespan'
               WHEN t.begin_year BETWEEN (p.century - 1) * 100 + p.lo - 1 AND (p.century - 1) * 100 + p.hi
                    AND NOT (t.begin_year = p.century * 100 AND coalesce(t.end_year, t.begin_year) > p.century * 100)
                   THEN 'matches_tendency'
               WHEN t.begin_year >= (p.century - 1) * 100
                    AND (t.begin_year < p.century * 100
                         OR (t.begin_year = p.century * 100 AND coalesce(t.end_year, t.begin_year) <= p.century * 100))
                   THEN 'wrong_part_of_century'
               WHEN t.begin_year >= p.century * 100 AND t.begin_year < (p.century + 1) * 100 THEN 'next_century'
               WHEN t.begin_year >= (p.century - 2) * 100 AND t.begin_year < (p.century - 1) * 100 THEN 'previous_century'
               ELSE 'other'
           END AS status
    FROM per_record p
    LEFT JOIN ts t USING (sector, obj_id)
    LEFT JOIN objects o ON o.obj_id = p.obj_id AND o.sector = p.sector
),
names AS (
    SELECT provider_id, any_value(value) AS provider_name
    FROM providers WHERE json_path = 'provider-info.provider-name' GROUP BY 1
)
SELECT c.sector, c.provider_id, n.provider_name, c.text_source, c.tendency, c.status,
       count(*) AS n_records,
       round(count(*) / sum(count(*)) OVER (PARTITION BY c.sector, c.provider_id, c.text_source, c.tendency), 4)
           AS share_of_provider_source_tendency,
       min(c.obj_id) AS example_obj_id,
       arg_min(c.date_text, c.obj_id) AS example_text,
       arg_min(c.begin_year, c.obj_id) AS example_begin,
       arg_min(c.end_year, c.obj_id) AS example_end
FROM classified c
LEFT JOIN names n USING (provider_id)
GROUP BY c.sector, c.provider_id, n.provider_name, c.text_source, c.tendency, c.status
ORDER BY c.sector, n_records DESC
