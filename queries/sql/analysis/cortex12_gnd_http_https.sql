-- cortex12_gnd_http_https: GND IDs that occur in both the http and the https form, per sector and overall, as
-- evidence for `CORTEX-12 GND http and https`.
-- Run with --root data/analysis.
-- GND IRIs: statements.target_uri and statements.node_uri matching ^https?://d-nb.info/gnd/<id>, trailing '/' stripped;
-- bare prefixes without an ID (`CORTEX-07 GND prefix without ID`) are left out.
-- Per sector (NULL = overall; an ID counts as "both" overall if the two forms occur in any sectors):
--   ids_http_only, ids_https_only, ids_both   distinct GND IDs
--   rec_http_on_both_ids / rec_https_on_both_ids   records using the http / https form of a "both" ID
--   rec_both_forms_in_record   records that use both forms of one ID themselves
--   rec_agent_scheme_mismatch   records where a ProvidedCHO creator/contributor target_uri and an Agent node_uri of
--                               the same record carry the same GND ID in different schemes (exact-string lookup miss)
--   ex_*   one example obj_id each (lowest hash)
WITH raw AS (
    SELECT sector, obj_id, target_uri AS iri, 'target' AS pos, class, property FROM statements
    WHERE target_uri LIKE 'http%://d-nb.info/gnd/%'
    UNION ALL
    SELECT sector, obj_id, node_uri, 'node', class, property FROM statements
    WHERE node_uri LIKE 'http%://d-nb.info/gnd/%'
),
g AS (
    SELECT sector, obj_id, pos, class, property,
           regexp_extract(iri, '^(https?)://d-nb\.info/gnd/', 1) AS scheme,
           rtrim(regexp_extract(iri, '^https?://d-nb\.info/gnd/(.*)$', 1), '/') AS gnd_id
    FROM raw
),
gu AS (
    SELECT DISTINCT sector::VARCHAR AS sector, obj_id, scheme, gnd_id FROM g WHERE gnd_id <> '' AND scheme <> ''
),
id_sec AS (
    SELECT sector, gnd_id, bool_or(scheme = 'http') AS h, bool_or(scheme = 'https') AS s FROM gu GROUP BY sector, gnd_id
),
id_all AS (
    SELECT gnd_id, bool_or(h) AS h, bool_or(s) AS s FROM id_sec GROUP BY gnd_id
),
rec_both AS (
    -- per sector: records on IDs that are "both" within the sector; overall: on IDs "both" overall
    SELECT u.sector, u.obj_id, u.scheme, u.gnd_id, 'sec' AS lvl
    FROM gu u SEMI JOIN (SELECT sector, gnd_id FROM id_sec WHERE h AND s) x USING (sector, gnd_id)
    UNION ALL
    SELECT NULL, u.obj_id, u.scheme, u.gnd_id, 'all'
    FROM gu u SEMI JOIN (SELECT gnd_id FROM id_all WHERE h AND s) x USING (gnd_id)
),
rec_in AS (
    SELECT lvl, sector, obj_id FROM rec_both GROUP BY lvl, sector, obj_id, gnd_id HAVING count(DISTINCT scheme) = 2
),
mis AS (
    SELECT DISTINCT c.sector::VARCHAR AS sector, c.obj_id
    FROM g c JOIN g a ON a.obj_id = c.obj_id AND a.gnd_id = c.gnd_id AND a.scheme <> c.scheme
    WHERE c.pos = 'target' AND c.class = 'ProvidedCHO' AND c.property IN ('creator', 'contributor') AND c.gnd_id <> ''
      AND a.pos = 'node' AND a.class = 'Agent' AND a.gnd_id <> ''
),
ids AS (
    SELECT sector, count(*) FILTER (WHERE h AND NOT s) AS ho, count(*) FILTER (WHERE s AND NOT h) AS so,
           count(*) FILTER (WHERE h AND s) AS bo, min(gnd_id) FILTER (WHERE h AND s) AS ex_id
    FROM id_sec GROUP BY sector
    UNION ALL
    SELECT NULL, count(*) FILTER (WHERE h AND NOT s), count(*) FILTER (WHERE s AND NOT h),
           count(*) FILTER (WHERE h AND s), min(gnd_id) FILTER (WHERE h AND s)
    FROM id_all
),
recs AS (
    SELECT sector, count(DISTINCT obj_id) FILTER (WHERE scheme = 'http') AS rh,
           count(DISTINCT obj_id) FILTER (WHERE scheme = 'https') AS rs,
           arg_min(obj_id, hash(obj_id)) FILTER (WHERE scheme = 'http') AS ex_h,
           arg_min(obj_id, hash(obj_id)) FILTER (WHERE scheme = 'https') AS ex_s
    FROM rec_both WHERE lvl = 'sec' GROUP BY sector
    UNION ALL
    SELECT NULL, count(DISTINCT obj_id) FILTER (WHERE scheme = 'http'), count(DISTINCT obj_id) FILTER (WHERE scheme = 'https'),
           arg_min(obj_id, hash(obj_id)) FILTER (WHERE scheme = 'http'), arg_min(obj_id, hash(obj_id)) FILTER (WHERE scheme = 'https')
    FROM rec_both WHERE lvl = 'all'
),
inrec AS (
    SELECT sector, count(DISTINCT obj_id) AS n, arg_min(obj_id, hash(obj_id)) AS ex FROM rec_in WHERE lvl = 'sec' GROUP BY sector
    UNION ALL
    SELECT NULL, count(DISTINCT obj_id), arg_min(obj_id, hash(obj_id)) FROM rec_in WHERE lvl = 'all'
),
misr AS (
    SELECT sector, count(*) AS n, arg_min(obj_id, hash(obj_id)) AS ex FROM mis GROUP BY sector
    UNION ALL
    SELECT NULL, count(*), arg_min(obj_id, hash(obj_id)) FROM mis
)
SELECT i.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = i.sector), 'All') AS sector_label,
       i.ho AS ids_http_only, i.so AS ids_https_only, i.bo AS ids_both,
       coalesce(r.rh, 0) AS rec_http_on_both_ids, coalesce(r.rs, 0) AS rec_https_on_both_ids,
       coalesce(n.n, 0) AS rec_both_forms_in_record, coalesce(m.n, 0) AS rec_agent_scheme_mismatch,
       i.ex_id AS ex_both_gnd_id, r.ex_h AS ex_rec_http, r.ex_s AS ex_rec_https, n.ex AS ex_rec_both_in_record,
       m.ex AS ex_rec_agent_mismatch
FROM ids i
LEFT JOIN recs r ON r.sector IS NOT DISTINCT FROM i.sector
LEFT JOIN inrec n ON n.sector IS NOT DISTINCT FROM i.sector
LEFT JOIN misr m ON m.sector IS NOT DISTINCT FROM i.sector
ORDER BY i.sector::BIGINT NULLS LAST;
