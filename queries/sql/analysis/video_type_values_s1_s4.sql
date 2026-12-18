-- video_type_values_s1_s4: video records (mediatype mt005) of sectors 1 (Archive) and 4 (Research) by type value of
-- the ProvidedCHO (dc:type and edm:hasType; '(none)' when a record has neither), with the data provider, the
-- hierarchy type and one example record.
-- (mt005_type_values_20261124.csv covers s2, s3, s5, s6, s7).
WITH video AS (
    SELECT obj_id, sector, hierarchy_type
    FROM objects
    WHERE sector IN (1, 4) AND mediatype = 5
),
types AS (
    SELECT s.obj_id, s.property, s.label, s.target_uri
    FROM statements s
    JOIN video v ON v.obj_id = s.obj_id AND v.sector = s.sector
    WHERE s.sector IN (1, 4) AND s.class = 'ProvidedCHO' AND s.property IN ('dcType', 'hasType')
),
per_record AS (
    SELECT v.obj_id, v.sector, v.hierarchy_type,
           coalesce(t.property, '(none)') AS property,
           coalesce(t.label, '(none)') AS type_value,
           t.target_uri
    FROM video v
    LEFT JOIN types t ON t.obj_id = v.obj_id
),
record_info AS (
    SELECT s.obj_id,
           max(CASE WHEN s.class = 'ProvidedCHO' AND s.property = 'title' THEN s.label END) AS title,
           max(CASE WHEN s.class = 'Aggregation' AND s.property = 'dataProvider'
                     AND s.value_kind = 'literal' THEN s.label END) AS data_provider
    FROM statements s
    JOIN video v ON v.obj_id = s.obj_id AND v.sector = s.sector
    WHERE s.sector IN (1, 4)
    GROUP BY s.obj_id
)
SELECT p.sector, p.property, p.type_value,
       any_value(p.target_uri) AS type_uri,
       count(DISTINCT p.obj_id) AS n_records,
       string_agg(DISTINCT p.hierarchy_type, ' | ') AS hierarchy_types,
       string_agg(DISTINCT r.data_provider, ' | ') AS providers,
       min(p.obj_id) AS example_obj_id,
       arg_min(r.title, p.obj_id) AS example_title
FROM per_record p
LEFT JOIN record_info r USING (obj_id)
GROUP BY p.sector, p.property, p.type_value
ORDER BY p.sector, n_records DESC
