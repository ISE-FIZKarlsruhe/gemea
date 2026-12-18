-- goethe_faust_3d_records: Goethe-Faust records whose media type is 3D (vocnet medientyp mt010 "3D model",
-- Goethe-Faust subset: ../goethe-faust/data/ids-all-goethe-faust.txt (one obj_id per line).
-- Also counts 3D records per sector over the full corpus (row_kind = full_corpus_count), so the result is useful
-- when the subset holds none. Titles, dc:type and isShownAt joined per record ( | separated). Run with --root data/analysis.
WITH ids AS (
    SELECT DISTINCT trim(column0) AS obj_id
    FROM read_csv('../goethe-faust/data/ids-all-goethe-faust.txt', header = false, all_varchar = true)
),
gf3d AS (
    SELECT o.* FROM objects o JOIN ids USING (obj_id) WHERE o.mediatype = 10
),
st AS (
    SELECT s.obj_id, s.class, s.property, coalesce(s.label, s.target_uri) AS v
    FROM statements s JOIN gf3d USING (obj_id)
    WHERE (s.class = 'ProvidedCHO' AND s.property IN ('title', 'dcType'))
       OR (s.class = 'Aggregation' AND s.property = 'isShownAt')
),
prov AS (
    SELECT provider_id, min(value) AS provider_name FROM providers
    WHERE json_path = 'provider-info.provider-name' GROUP BY provider_id
)
SELECT 'goethe_faust_record' AS row_kind, g.obj_id, g.sector, g.provider_id, p.provider_name,
       (SELECT string_agg(DISTINCT v, ' | ') FROM st WHERE st.obj_id = g.obj_id AND property = 'title') AS title,
       (SELECT string_agg(DISTINCT v, ' | ') FROM st WHERE st.obj_id = g.obj_id AND property = 'dcType') AS dc_type,
       g.edm_type, g.mediatype, 'http://ddb.vocnet.org/medientyp/mt010' AS mediatype_uri,
       (SELECT string_agg(DISTINCT v, ' | ') FROM st WHERE st.obj_id = g.obj_id AND property = 'isShownAt') AS isShownAt,
       NULL::BIGINT AS n_records
FROM gf3d g LEFT JOIN prov p USING (provider_id)
UNION ALL
SELECT 'full_corpus_count', NULL, sector, NULL, NULL, NULL, NULL, NULL, 10, 'http://ddb.vocnet.org/medientyp/mt010', NULL, count(*)
FROM objects WHERE mediatype = 10 GROUP BY sector
ORDER BY row_kind DESC, sector, obj_id;
