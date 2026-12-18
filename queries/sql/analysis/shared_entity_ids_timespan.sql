-- shared_entity_ids_timespan: class TimeSpan part of shared_entity_ids_by_class (split per class 2026-12-16: the
-- four-class query ran out of disk at 86 GiB of spill). Entity IDs (node_uri) used by more than one record, and whether their descriptions differ between records (GeMeA draft 11 `shared entity ids`, gemea #15;
-- GEMEA sprint-01 quality specs, 2026-12-16); also the count for `DDBEDM-28 entity IDs shared across records`
--, which added the type and ext groups and the cross-sector count.
-- Event is in ddbedm26_shared_event_ids.sql (DDBEDM-26).
-- Run with --root data/analysis or data/analysis_goethe_faust.
-- Unit = (record, class, node_uri). id_form: bare32 (^[A-Z0-9]{32}$), gnd_iri (d-nb.info/gnd), other_iri (other
-- http(s)), pointer (starts with "#/"), other.
-- Property groups and their per-unit signature (hash of the sorted distinct values; 0 = group not stated):
--   prefLabel      lower-cased, trimmed, whitespace-collapsed label
--   prefLabel_raw  label as stored (case and blanks kept): differs while prefLabel agrees = cosmetic only
--   altLabel, note none of the four classes has these properties in the corpus (columns kept, always 0)
--   coords         Place lat / long / alt (property name + value)
--   bounds         TimeSpan begin / end (property name + value)
--   type           rdf:type / edm:hasType / dc:type of the node (properties type, hasType, dcType; value as above)
--   ext            any other property whose target_uri is an http(s) IRI (owl:sameAs, GND or other external target;
--                  in the corpus this is mainly Agent isPartOf to provider organisations)
--   rest           every other property (property name + target_uri or normalised label), e.g. Agent wasPresentAt,
--                  Concept notation. Note: Agent wasPresentAt points at the record's own Event node, so it differs for
--                  nearly every shared Agent by construction.
-- differ_<g>        = the ID's records carry more than one signature, a record without the group included
-- differ_<g>_stated = same, only among records that state the group; differ_any(_stated) = any group (raw excluded)
-- part = 'summary': per class x sector (+ All across sectors, sector NULL) x id_form; shared_ids_cross_sector (All
--   rows only) = shared IDs whose records lie in more than one sector.
-- (cross_class is in shared_entity_ids_cross_class.sql)
-- was part = 'cross_class': per id_form and class combination, IDs that occur under more than one of the four classes
--   (class = the combination, e.g. 'Agent+Concept'; shared_ids = such IDs; units_on_shared_ids = records holding them).
-- part = 'example': per class x id_form the 5 shared IDs (All) with the most records that differ (stated) in
--   prefLabel (bounds for TimeSpan), with two differing values and an obj_id for each.
WITH units AS MATERIALIZED (
    SELECT DISTINCT class, sector, obj_id, node_uri FROM statements
    WHERE class = 'TimeSpan' AND node_uri IS NOT NULL
),
ids AS MATERIALIZED (
    SELECT class, node_uri, count(DISTINCT obj_id) AS n_rec FROM units GROUP BY class, node_uri
),
sh AS MATERIALIZED (
    SELECT u.* FROM units u SEMI JOIN (SELECT class, node_uri FROM ids WHERE n_rec > 1) x USING (class, node_uri)
),
vals AS (
    SELECT s.class, s.obj_id, s.node_uri,
           CASE WHEN s.property IN ('prefLabel', 'altLabel', 'note') THEN s.property
                WHEN s.class = 'Place' AND s.property IN ('lat', 'long', 'alt') THEN 'coords'
                WHEN s.class = 'TimeSpan' AND s.property IN ('begin', 'end') THEN 'bounds'
                WHEN s.property IN ('type', 'hasType', 'dcType') THEN 'type'
                WHEN regexp_matches(s.target_uri, '^https?://') THEN 'ext'
                ELSE 'rest' END AS grp,
           CASE WHEN s.property IN ('prefLabel', 'altLabel', 'note')
                THEN regexp_replace(lower(trim(s.label)), '\s+', ' ', 'g')
                ELSE s.property || '=' || coalesce(s.target_uri, regexp_replace(lower(trim(s.label)), '\s+', ' ', 'g'))
                END AS v,
           CASE WHEN s.property = 'prefLabel' THEN s.label END AS v_raw
    FROM statements s SEMI JOIN sh USING (class, obj_id, node_uri)
    WHERE s.class = 'TimeSpan' AND (s.label IS NOT NULL OR s.target_uri IS NOT NULL)
),
gsig AS (
    SELECT class, obj_id, node_uri, grp,
           hash(list_sort(list_distinct(list(v)))) AS h,
           hash(list_sort(list_distinct(list(v_raw) FILTER (WHERE v_raw IS NOT NULL)))) AS h_raw
    FROM vals WHERE v IS NOT NULL GROUP BY ALL
),
sig AS MATERIALIZED (
    SELECT u.class, u.sector::VARCHAR AS sector, u.obj_id, u.node_uri,
           coalesce(max(g.h) FILTER (WHERE g.grp = 'prefLabel'), 0) AS s_pref,
           coalesce(max(g.h_raw) FILTER (WHERE g.grp = 'prefLabel'), 0) AS s_raw,
           coalesce(max(g.h) FILTER (WHERE g.grp = 'altLabel'), 0) AS s_alt,
           coalesce(max(g.h) FILTER (WHERE g.grp = 'note'), 0) AS s_note,
           coalesce(max(g.h) FILTER (WHERE g.grp = 'coords'), 0) AS s_coords,
           coalesce(max(g.h) FILTER (WHERE g.grp = 'bounds'), 0) AS s_bounds,
           coalesce(max(g.h) FILTER (WHERE g.grp = 'type'), 0) AS s_type,
           coalesce(max(g.h) FILTER (WHERE g.grp = 'ext'), 0) AS s_ext,
           coalesce(max(g.h) FILTER (WHERE g.grp = 'rest'), 0) AS s_rest
    FROM sh u LEFT JOIN gsig g USING (class, obj_id, node_uri)
    GROUP BY u.class, u.sector, u.obj_id, u.node_uri
),
per_id AS (
    -- grouping set: per sector (IDs shared within the sector) and across sectors (sector NULL)
    SELECT class, sector, node_uri, count(DISTINCT obj_id) AS n_rec, count(DISTINCT sector) AS n_sec,
           count(DISTINCT s_type) AS dt, count(DISTINCT nullif(s_type, 0)) AS dts,
           count(DISTINCT s_ext) AS de, count(DISTINCT nullif(s_ext, 0)) AS des,
           count(DISTINCT s_pref) AS dp, count(DISTINCT nullif(s_pref, 0)) AS dps,
           count(DISTINCT s_raw) AS dr, count(DISTINCT nullif(s_raw, 0)) AS drs,
           count(DISTINCT s_alt) AS da, count(DISTINCT nullif(s_alt, 0)) AS das,
           count(DISTINCT s_note) AS dn, count(DISTINCT nullif(s_note, 0)) AS dns,
           count(DISTINCT s_coords) AS dc, count(DISTINCT nullif(s_coords, 0)) AS dcs,
           count(DISTINCT s_bounds) AS db, count(DISTINCT nullif(s_bounds, 0)) AS dbs,
           count(DISTINCT s_rest) AS dx, count(DISTINCT nullif(s_rest, 0)) AS dxs
    FROM sig GROUP BY GROUPING SETS ((class, sector, node_uri), (class, node_uri))
),
formed AS (
    SELECT *,
           CASE WHEN regexp_matches(node_uri, '^[A-Z0-9]{32}$') THEN 'bare32'
                WHEN regexp_matches(node_uri, '^https?://d-nb\.info/gnd') THEN 'gnd_iri'
                WHEN regexp_matches(node_uri, '^https?://') THEN 'other_iri'
                WHEN starts_with(node_uri, '#/') THEN 'pointer'
                ELSE 'other' END AS id_form
    FROM per_id WHERE n_rec > 1
),
all_ids AS (
    SELECT class, sector::VARCHAR AS sector, node_uri FROM units
    UNION ALL SELECT DISTINCT class, NULL, node_uri FROM units
),
ids_distinct AS (
    SELECT class, sector,
           CASE WHEN regexp_matches(node_uri, '^[A-Z0-9]{32}$') THEN 'bare32'
                WHEN regexp_matches(node_uri, '^https?://d-nb\.info/gnd') THEN 'gnd_iri'
                WHEN regexp_matches(node_uri, '^https?://') THEN 'other_iri'
                WHEN starts_with(node_uri, '#/') THEN 'pointer'
                ELSE 'other' END AS id_form,
           count(DISTINCT node_uri) AS ids_distinct
    FROM all_ids GROUP BY ALL
),
summary AS (
    SELECT class, sector, id_form, count(*) AS shared_ids, sum(n_rec) AS units_on_shared_ids, max(n_rec) AS max_records_per_id,
           count(*) FILTER (WHERE dp > 1) AS differ_prefLabel, count(*) FILTER (WHERE dps > 1) AS differ_prefLabel_stated,
           count(*) FILTER (WHERE dr > 1) AS differ_prefLabel_raw, count(*) FILTER (WHERE drs > 1) AS differ_prefLabel_raw_stated,
           count(*) FILTER (WHERE da > 1) AS differ_altLabel, count(*) FILTER (WHERE das > 1) AS differ_altLabel_stated,
           count(*) FILTER (WHERE dn > 1) AS differ_note, count(*) FILTER (WHERE dns > 1) AS differ_note_stated,
           count(*) FILTER (WHERE dc > 1) AS differ_coords, count(*) FILTER (WHERE dcs > 1) AS differ_coords_stated,
           count(*) FILTER (WHERE db > 1) AS differ_bounds, count(*) FILTER (WHERE dbs > 1) AS differ_bounds_stated,
           count(*) FILTER (WHERE dt > 1) AS differ_type, count(*) FILTER (WHERE dts > 1) AS differ_type_stated,
           count(*) FILTER (WHERE de > 1) AS differ_ext, count(*) FILTER (WHERE des > 1) AS differ_ext_stated,
           count(*) FILTER (WHERE dx > 1) AS differ_rest, count(*) FILTER (WHERE dxs > 1) AS differ_rest_stated,
           count(*) FILTER (WHERE dp > 1 OR da > 1 OR dn > 1 OR dc > 1 OR db > 1 OR dt > 1 OR de > 1 OR dx > 1) AS differ_any,
           count(*) FILTER (WHERE dps > 1 OR das > 1 OR dns > 1 OR dcs > 1 OR dbs > 1 OR dts > 1 OR des > 1 OR dxs > 1) AS differ_any_stated,
           CASE WHEN sector IS NULL THEN count(*) FILTER (WHERE n_sec > 1) END AS shared_ids_cross_sector
    FROM formed GROUP BY class, sector, id_form
),
recs AS (
    SELECT s.class, s.sector, f.id_form, count(DISTINCT s.obj_id) AS records_with_shared_id
    FROM sig s JOIN formed f ON f.class = s.class AND f.node_uri = s.node_uri AND f.sector = s.sector
    GROUP BY ALL
    UNION ALL
    SELECT s.class, NULL, f.id_form, count(DISTINCT s.obj_id)
    FROM sig s JOIN formed f ON f.class = s.class AND f.node_uri = s.node_uri AND f.sector IS NULL
    GROUP BY ALL
),
top_ex AS (
    SELECT * FROM (
        SELECT class, id_form, node_uri, n_rec,
               row_number() OVER (PARTITION BY class, id_form ORDER BY n_rec DESC, node_uri) AS rk
        FROM formed
        WHERE sector IS NULL AND ((class <> 'TimeSpan' AND dps > 1) OR (class = 'TimeSpan' AND dbs > 1))
    ) WHERE rk <= 5
),
ex_vals AS (
    SELECT t.class, t.id_form, t.node_uri, t.n_rec, s.obj_id,
           string_agg(DISTINCT CASE WHEN t.class = 'TimeSpan' THEN s.property || '=' || s.label ELSE s.label END,
                      ' ; ' ORDER BY CASE WHEN t.class = 'TimeSpan' THEN s.property || '=' || s.label ELSE s.label END) AS val
    FROM top_ex t JOIN statements s ON s.class = t.class AND s.node_uri = t.node_uri
    WHERE (t.class <> 'TimeSpan' AND s.property = 'prefLabel') OR (t.class = 'TimeSpan' AND s.property IN ('begin', 'end'))
    GROUP BY ALL
),
ex AS (
    SELECT class, id_form, node_uri, any_value(n_rec) AS n_rec,
           min(val) AS value_a, arg_min(obj_id, val) AS obj_a, max(val) AS value_b, arg_max(obj_id, val) AS obj_b
    FROM ex_vals GROUP BY class, id_form, node_uri
)
SELECT 'summary' AS part, m.class, m.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = m.sector), 'All') AS sector_label,
       m.id_form, d.ids_distinct, m.shared_ids, r.records_with_shared_id, m.units_on_shared_ids, m.max_records_per_id,
       m.differ_prefLabel, m.differ_prefLabel_stated, m.differ_prefLabel_raw, m.differ_prefLabel_raw_stated,
       m.differ_altLabel, m.differ_altLabel_stated, m.differ_note, m.differ_note_stated,
       m.differ_coords, m.differ_coords_stated, m.differ_bounds, m.differ_bounds_stated,
       m.differ_type, m.differ_type_stated, m.differ_ext, m.differ_ext_stated,
       m.differ_rest, m.differ_rest_stated, m.differ_any, m.differ_any_stated, m.shared_ids_cross_sector,
       NULL AS node_uri, NULL AS value_a, NULL AS obj_a, NULL AS value_b, NULL AS obj_b
FROM summary m
JOIN ids_distinct d ON d.class = m.class AND d.sector IS NOT DISTINCT FROM m.sector AND d.id_form = m.id_form
JOIN recs r ON r.class = m.class AND r.sector IS NOT DISTINCT FROM m.sector AND r.id_form = m.id_form
UNION ALL
SELECT 'example', class, NULL, 'All', id_form, NULL, NULL, NULL, n_rec, NULL,
       NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
       NULL, NULL, NULL, NULL, NULL,
       node_uri, value_a, obj_a, value_b, obj_b
FROM ex
ORDER BY part DESC, class, sector NULLS FIRST, id_form, units_on_shared_ids DESC;
