-- cortex_issue_records: records affected by six DDB-EDM cortex issues, per sector and in total (sector 0), with all
-- records of the sector as denominator, and one example record (smallest obj_id) with its title; for CORTEX-22 also
-- the records with a checkable century text (n_records_checked) as a second denominator.
-- Each issue reuses the definition of its own query; see that query for limits:
--   CORTEX-05 concatenated URIs        ddb_issue_counts.sql (CTE concat)
--   CORTEX-18 LIDO alias type URIs     lido_alias_event_types.sql: record with >= 1 event typed by an alias URI
--   CORTEX-21 event type lost          Parquet stand-in for compare_event_type_view.py (s3.sqlite, pairs by position):
--                                      every EDM event of the record is lido00003 "Unknown event", while the portal
--                                      field "Ereignis" (view flex_mus_neu_100) names a type other than
--                                      "Unspezifiziertes Ereignis"; a lower bound (records with some typed events
--                                      are left out)
--   CORTEX-22 century offset           century_timespan_offset.sql: status next_century or wrong_part_of_century,
--                                      either text source (created, portal "wann")
--   CORTEX-24 day-count index dates    index_day_count_dates.sql: record with view begin_time or end_time
--   CORTEX-25 internal IDs             internal_ids.sql: record with >= 1 node whose id is not a URI
-- Run from the gemea folder (reads data/reference/lido-event-types.csv), with --root data/analysis or
-- --root data/analysis_goethe_faust.
WITH
c05 AS (
    SELECT DISTINCT 'CORTEX-05' AS defect, sector, obj_id FROM statements
    WHERE target_uri LIKE 'http%http%'
      AND regexp_matches(target_uri, '^https?://.+https?://')
      AND NOT regexp_matches(regexp_extract(target_uri, '^(https?://.+?)([\s;,|]*)https?://', 1), '[?=]')
      AND regexp_matches(regexp_extract(target_uri, '^(https?://.+?)([\s;,|]*)https?://', 1), '[0-9X]/?$')
),
lido_alias AS (
    SELECT trim(a) AS type_uri
    FROM (SELECT unnest(string_split(aliases, ' | ')) AS a
          FROM read_csv('data/reference/lido-event-types.csv', header = true) WHERE aliases IS NOT NULL)
),
c18 AS (
    SELECT DISTINCT 'CORTEX-18' AS defect, s.sector, s.obj_id FROM statements s
    SEMI JOIN lido_alias a ON a.type_uri = s.target_uri
    WHERE s.class = 'Event' AND s.property = 'hasType'
),
ev_types AS (
    SELECT sector, obj_id,
           bool_and(target_uri = 'http://terminology.lido-schema.org/lido00003') AS all_unknown
    FROM statements WHERE class = 'Event' AND property = 'hasType' GROUP BY ALL
),
c21 AS (
    SELECT DISTINCT 'CORTEX-21' AS defect, e.sector, e.obj_id FROM ev_types e
    JOIN record_fields r ON r.sector = e.sector AND r.obj_id = e.obj_id
    WHERE e.all_unknown AND r.block = 'view' AND r.field_key = 'flex_mus_neu_100'
      AND r.value IS NOT NULL AND r.value <> 'Unspezifiziertes Ereignis'
),
-- CORTEX-22: century_timespan_offset.sql, cut to what the status needs
txt AS (
    SELECT sector, obj_id, 'created' AS text_source, label AS date_text FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'created' AND label IS NOT NULL
    UNION ALL
    SELECT sector, obj_id, 'view_wann', value FROM record_fields
    WHERE block = 'view' AND field_key = 'flex_mus_neu_130' AND value IS NOT NULL
),
cent AS (
    SELECT sector, obj_id, text_source,
           TRY_CAST(regexp_extract(date_text, '(\d{1,2})\.\s*(Jahrhundert|Jh)', 1) AS INTEGER) AS century,
           rtrim(lower(regexp_extract(date_text, '^(.*?)\d{1,2}\.\s*(Jahrhundert|Jh)', 1))) AS prefix
    FROM txt
    WHERE regexp_matches(date_text, '\d{1,2}\.\s*(Jahrhundert|Jh)')
      AND NOT regexp_matches(date_text, 'v\.\s*Chr|vor Chr|BC')
),
tend AS (
    SELECT *, CASE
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
        ELSE 'none' END AS tendency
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
per_text AS (
    -- per record and text source, as in century_timespan_offset.sql; a record counts if either source is offset
    SELECT sector, obj_id, text_source, min(century) AS century, min(tendency) AS tendency, min(lo) AS lo, min(hi) AS hi
    FROM win GROUP BY sector, obj_id, text_source
),
ts AS (
    SELECT sector, obj_id,
           min(TRY_CAST(regexp_extract(label, '^(-?\d{1,4})', 1) AS INTEGER)) FILTER (WHERE property = 'begin') AS begin_year,
           max(TRY_CAST(regexp_extract(label, '^(-?\d{1,4})', 1) AS INTEGER)) FILTER (WHERE property = 'end') AS end_year
    FROM statements WHERE class = 'TimeSpan' AND property IN ('begin', 'end') GROUP BY sector, obj_id
),
c22 AS (
    SELECT DISTINCT 'CORTEX-22' AS defect, p.sector, p.obj_id
    FROM per_text p JOIN ts t USING (sector, obj_id)
    WHERE p.tendency <> 'range' AND t.begin_year IS NOT NULL
      AND NOT (t.begin_year BETWEEN (p.century - 1) * 100 + p.lo - 1 AND (p.century - 1) * 100 + p.hi
               AND NOT (t.begin_year = p.century * 100 AND coalesce(t.end_year, t.begin_year) > p.century * 100))
      AND t.begin_year >= (p.century - 1) * 100 AND t.begin_year < (p.century + 1) * 100
),
-- second denominator for CORTEX-22: records with a checkable century text (not a range, with a TimeSpan begin)
c22_checked AS (
    SELECT sector::INTEGER AS sector, count(DISTINCT obj_id) AS n_checked
    FROM per_text JOIN ts USING (sector, obj_id)
    WHERE tendency <> 'range' AND begin_year IS NOT NULL
    GROUP BY ALL
    UNION ALL
    SELECT 0, count(DISTINCT obj_id)
    FROM per_text JOIN ts USING (sector, obj_id)
    WHERE tendency <> 'range' AND begin_year IS NOT NULL
),
c24 AS (
    SELECT DISTINCT 'CORTEX-24' AS defect, sector, obj_id FROM record_fields
    WHERE block = 'view' AND field_key IN ('begin_time', 'end_time')
),
c25 AS (
    SELECT DISTINCT 'CORTEX-25' AS defect, sector, obj_id FROM statements
    WHERE node_uri IS NOT NULL
      AND NOT (node_uri LIKE 'http://%' OR node_uri LIKE 'https://%' OR node_uri LIKE 'urn:%')
),
hits AS (
    SELECT * FROM c05 UNION ALL SELECT * FROM c18 UNION ALL SELECT * FROM c21
    UNION ALL SELECT * FROM c22 UNION ALL SELECT * FROM c24 UNION ALL SELECT * FROM c25
),
issues AS (
    SELECT * FROM (VALUES
        ('CORTEX-05', 'concatenated URIs'), ('CORTEX-18', 'LIDO alias type URIs'), ('CORTEX-21', 'event type lost'),
        ('CORTEX-22', 'century offset in time-span'), ('CORTEX-24', 'day-count index dates'),
        ('CORTEX-25', 'internal IDs instead of URIs')) AS t(defect, label)
),
size AS (
    SELECT sector::INTEGER AS sector, count(*) AS n_records FROM objects GROUP BY ALL
    UNION ALL SELECT 0, count(*) FROM objects
),
counts AS (
    SELECT defect, sector::INTEGER AS sector, count(*) AS n_records_affected, min(obj_id) AS example_obj_id
    FROM hits GROUP BY ALL
    UNION ALL
    SELECT defect, 0, count(*), min(obj_id) FROM hits GROUP BY defect
),
titles AS (
    SELECT obj_id, min(label) AS title FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'title' AND obj_id IN (SELECT example_obj_id FROM counts)
    GROUP BY obj_id
)
SELECT i.defect, i.label, s.sector, coalesce(l.sector_label, 'All sectors') AS sector_label,
       coalesce(c.n_records_affected, 0) AS n_records_affected, s.n_records,
       round(100.0 * coalesce(c.n_records_affected, 0) / s.n_records, 2) AS pct_records,
       CASE WHEN i.defect = 'CORTEX-22' THEN coalesce(k.n_checked, 0) END AS n_records_checked,
       CASE WHEN i.defect = 'CORTEX-22' AND k.n_checked > 0
            THEN round(100.0 * coalesce(c.n_records_affected, 0) / k.n_checked, 2) END AS pct_of_checked,
       c.example_obj_id, t.title AS example_title
FROM issues i
CROSS JOIN size s
LEFT JOIN counts c ON c.defect = i.defect AND c.sector = s.sector
LEFT JOIN c22_checked k ON k.sector = s.sector
LEFT JOIN titles t ON t.obj_id = c.example_obj_id
LEFT JOIN sector_labels l ON l.sector = s.sector
ORDER BY i.defect, s.sector
