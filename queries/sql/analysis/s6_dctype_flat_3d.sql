-- (painting, drawing, print, photograph: the image can be a digital reproduction) or 3D (vessel, sculpture: the
-- image is a picture of the object) by hand. No tag column is filled here.
-- dc:type split as in s5_mt002_dctype_profile: one value per ProvidedCHO dcType statement, trimmed; a record with
-- two dc:types counts under both; records without dc:type form the row "(no dc:type)".
-- Columns: rank, dc_type, n_records, pct_of_s6 (of all sector-6 records), n_with_isShownBy (Aggregation isShownBy
-- present), n_mt007 (objects.mediatype 7 "No digital representation"), example_obj_id + example_title (lowest hash).
-- Top 200 dc:types by records (the "(no dc:type)" row competes for a place), then "(other dc:types: N)" (rank 201,
-- records counted once), "(records with a top-200 dc:type)" (rank 202, coverage) and "(all sector 6)" (rank 203).
-- Run with --root data/analysis.
WITH r AS (
    SELECT obj_id, mediatype FROM objects WHERE sector = 6
),
total AS (SELECT count(*) AS n FROM r),
t AS (
    SELECT DISTINCT obj_id, nullif(trim(label), '') AS dc_type
    FROM statements WHERE sector = 6 AND class = 'ProvidedCHO' AND property = 'dcType'
),
shown AS (
    SELECT DISTINCT obj_id FROM statements WHERE sector = 6 AND class = 'Aggregation' AND property = 'isShownBy'
),
title AS (
    SELECT obj_id, min(label) AS title FROM statements WHERE sector = 6 AND class = 'ProvidedCHO' AND property = 'title'
    GROUP BY obj_id
),
j AS (
    SELECT r.obj_id, coalesce(t.dc_type, '(no dc:type)') AS dc_type,
           s.obj_id IS NOT NULL AS has_shown, r.mediatype = 7 AS is_mt007
    FROM r LEFT JOIN (SELECT * FROM t WHERE dc_type IS NOT NULL) t USING (obj_id) LEFT JOIN shown s USING (obj_id)
),
agg AS (
    SELECT dc_type, count(DISTINCT obj_id) AS n_records,
           count(DISTINCT obj_id) FILTER (WHERE has_shown) AS n_with_isShownBy,
           count(DISTINCT obj_id) FILTER (WHERE is_mt007) AS n_mt007,
           arg_min(obj_id, hash(obj_id)) AS example_obj_id
    FROM j GROUP BY dc_type
),
ranked AS (
    SELECT *, row_number() OVER (ORDER BY n_records DESC, dc_type) AS rank FROM agg
),
top AS (
    SELECT rank, dc_type, n_records, n_with_isShownBy, n_mt007, example_obj_id FROM ranked WHERE rank <= 200
),
rest_types AS (SELECT dc_type FROM ranked WHERE rank > 200),
rest AS (
    SELECT 201 AS rank, '(other dc:types: ' || (SELECT count(*) FROM rest_types) || ')' AS dc_type,
           count(DISTINCT obj_id) AS n_records,
           count(DISTINCT obj_id) FILTER (WHERE has_shown) AS n_with_isShownBy,
           count(DISTINCT obj_id) FILTER (WHERE is_mt007) AS n_mt007,
           NULL::VARCHAR AS example_obj_id
    FROM j WHERE dc_type IN (SELECT dc_type FROM rest_types)
),
top_cover AS (
    SELECT 202 AS rank, '(records with a top-200 dc:type)' AS dc_type,
           count(DISTINCT obj_id) AS n_records,
           count(DISTINCT obj_id) FILTER (WHERE has_shown) AS n_with_isShownBy,
           count(DISTINCT obj_id) FILTER (WHERE is_mt007) AS n_mt007,
           NULL::VARCHAR AS example_obj_id
    FROM j WHERE dc_type IN (SELECT dc_type FROM top)
),
alls AS (
    SELECT 203 AS rank, '(all sector 6)' AS dc_type, count(DISTINCT obj_id) AS n_records,
           count(DISTINCT obj_id) FILTER (WHERE has_shown) AS n_with_isShownBy,
           count(DISTINCT obj_id) FILTER (WHERE is_mt007) AS n_mt007,
           NULL::VARCHAR AS example_obj_id
    FROM j
),
u AS (
    SELECT * FROM top UNION ALL SELECT * FROM rest UNION ALL SELECT * FROM top_cover UNION ALL SELECT * FROM alls
)
SELECT u.rank, u.dc_type, u.n_records, round(100.0 * u.n_records / total.n, 2) AS pct_of_s6,
       u.n_with_isShownBy, round(100.0 * u.n_with_isShownBy / u.n_records, 1) AS pct_with_isShownBy,
       u.n_mt007, u.example_obj_id, ti.title AS example_title, NULL::VARCHAR AS flat_3d
FROM u CROSS JOIN total LEFT JOIN title ti ON ti.obj_id = u.example_obj_id
ORDER BY u.rank;
