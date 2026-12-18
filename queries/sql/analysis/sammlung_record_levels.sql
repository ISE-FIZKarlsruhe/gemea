-- sammlung_record_levels: on which node a collection link would go, for records with the portal view field
-- Run with --root data/analysis.
-- Long format (field, section, sector, key, n):
--   total        records with the field
--   htype        records with a ProvidedCHO hierarchy type ('with htype') and the top 5 htypes (label)
--   parent       records with ProvidedCHO isPartOf (any), isPartOf as link (resource), isPartOf as text, and with a
--                PhysicalThing ancestor node (hierarchy parent)
--   mediatype    records per media type
--   bestand_top  (Bestand only) top 20 values with records
--   bestand_anc  (Bestand only) records with a PhysicalThing ancestor of htype_030 (Bestand / Fonds), and records
--                whose value equals (case-insensitive, trimmed) the title of such an ancestor; also against ancestors
--                of any htype, since htype_030 does not occur in the corpus (collection_membership_signals.sql)
-- sector is grouped as text (DuckDB perfect-hash aggregate error on GROUPING SETS, 2026-12-12).
WITH v AS (
    SELECT DISTINCT CASE field_key WHEN 'flex_mus_neu_450' THEN 'Sammlung' ELSE 'Bestand' END AS field,
           obj_id, trim(value) AS val
    FROM record_fields
    WHERE block = 'view' AND field_key IN ('flex_mus_neu_450', 'flex_arch_001') AND nullif(trim(value), '') IS NOT NULL
),
r AS (
    SELECT DISTINCT v.field, v.obj_id, o.sector::VARCHAR AS sector, o.hierarchy_type, o.mediatype
    FROM v JOIN (SELECT obj_id, sector, hierarchy_type, mediatype FROM objects) o USING (obj_id)
),
ip AS (
    SELECT obj_id, bool_or(target_uri IS NOT NULL) AS ip_link, bool_or(target_uri IS NULL) AS ip_text
    FROM statements s SEMI JOIN (SELECT DISTINCT obj_id FROM v) x USING (obj_id)
    WHERE class = 'ProvidedCHO' AND property = 'isPartOf' GROUP BY obj_id
),
anc AS (
    SELECT t.obj_id, t.node_uri, lower(trim(t.label)) AS k, h.label AS htype
    FROM statements t SEMI JOIN (SELECT DISTINCT obj_id FROM v) x USING (obj_id)
    LEFT JOIN (SELECT obj_id, node_uri, regexp_extract(coalesce(target_uri, label), '(ht|htype_)0*([0-9]+)', 2) AS label
               FROM statements WHERE class = 'PhysicalThing' AND property = 'hierarchyType') h USING (obj_id, node_uri)
    WHERE t.class = 'PhysicalThing' AND t.property = 'title'
),
anc_rec AS (SELECT DISTINCT obj_id FROM statements WHERE class = 'PhysicalThing'),
rows AS (
    SELECT field, 'total' AS section, sector, 'records with the field' AS key, count(*) AS n FROM r GROUP BY GROUPING SETS ((field, sector), (field))
    UNION ALL
    SELECT field, 'htype', sector, 'with htype', count(*) FILTER (WHERE hierarchy_type IS NOT NULL) FROM r GROUP BY GROUPING SETS ((field, sector), (field))
    UNION ALL
    SELECT field, 'htype', sector, key, n FROM (
        SELECT r.field, r.sector, coalesce(hl.htype_label, '(none)') AS key, count(*) AS n,
               row_number() OVER (PARTITION BY r.field, r.sector ORDER BY count(*) DESC) AS rk
        FROM r LEFT JOIN htype_labels hl USING (hierarchy_type) GROUP BY r.field, r.sector, hl.htype_label) WHERE rk <= 5
    UNION ALL
    SELECT r.field, 'parent', r.sector, k.key, count(*) FILTER (WHERE CASE k.key
               WHEN 'isPartOf any' THEN ip.obj_id IS NOT NULL WHEN 'isPartOf link' THEN coalesce(ip.ip_link, false)
               WHEN 'isPartOf text' THEN coalesce(ip.ip_text, false) ELSE a.obj_id IS NOT NULL END)
    FROM r LEFT JOIN ip USING (obj_id) LEFT JOIN anc_rec a USING (obj_id),
         (VALUES ('isPartOf any'), ('isPartOf link'), ('isPartOf text'), ('PhysicalThing ancestor')) k(key)
    GROUP BY GROUPING SETS ((r.field, r.sector, k.key), (r.field, k.key))
    UNION ALL
    SELECT r.field, 'mediatype', r.sector, coalesce(ml.mediatype_label, '(none)'), count(*)
    FROM r LEFT JOIN mediatype_labels ml USING (mediatype) GROUP BY r.field, r.sector, ml.mediatype_label
    UNION ALL
    SELECT 'Bestand', 'bestand_top', NULL, val, n FROM (
        SELECT val, count(DISTINCT obj_id) AS n FROM v WHERE field = 'Bestand' GROUP BY val ORDER BY n DESC, val LIMIT 20)
    UNION ALL
    SELECT 'Bestand', 'bestand_anc', r.sector, k.key, count(DISTINCT r.obj_id) FILTER (WHERE CASE k.key
               WHEN 'with htype_030 ancestor' THEN a.htype = '30'
               WHEN 'value = htype_030 ancestor title' THEN a.htype = '30' AND a.k = lower(v.val)
               WHEN 'with any ancestor title' THEN a.obj_id IS NOT NULL
               ELSE a.k = lower(v.val) END)
    FROM r JOIN v ON v.obj_id = r.obj_id AND v.field = 'Bestand' LEFT JOIN anc a ON a.obj_id = r.obj_id,
         (VALUES ('with htype_030 ancestor'), ('value = htype_030 ancestor title'), ('with any ancestor title'),
                 ('value = any ancestor title')) k(key)
    WHERE r.field = 'Bestand'
    GROUP BY GROUPING SETS ((r.sector, k.key), (k.key))
)
SELECT field, section, sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = rows.sector), 'All') AS sector_label,
       key, n
FROM rows
ORDER BY field DESC, CASE section WHEN 'total' THEN 1 WHEN 'htype' THEN 2 WHEN 'parent' THEN 3 WHEN 'mediatype' THEN 4 ELSE 5 END,
         section, sector::BIGINT NULLS FIRST, n DESC;
