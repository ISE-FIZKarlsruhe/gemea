-- physicalthing_match_key_check: is hierarchyPosition unique per provider, or only per finding aid (isPartOf parent)?
-- Step 1 of the PhysicalThing -> CHO link table for gemea draft 18 (#20;
-- Full corpus: run with --root data/analysis.
-- Populations:
--   pt   edm:PhysicalThing nodes, one unit per distinct node_uri (sector 1 copies each ancestor into every record
--        below it); provider = provider_id of the holding record; parent = isPartOf as a bare 32-character id
--        (node_int id of the parent PhysicalThing, or the last path segment of the ext_uri item IRI).
--   cho  ProvidedCHOs with a hierarchyPosition; parent = isPartOf (node_int / ext_uri / node_ext) as a bare id.
-- Keys: provider_pos = (provider, hierarchyPosition); provider_pos_parent = (provider, hierarchyPosition, parent).
-- One row per population x key: keys, keys with >1 distinct title, with >1 distinct hierarchyType, with either,
-- with >1 distinct unit id, and one example key of each collision kind (title / htype) with two of its values.
-- Extra row kind 'pt_node_inconsistent': PhysicalThing node_uris whose copies disagree on any of the five fields.
WITH pt_rows AS (
    SELECT s.obj_id, s.node_uri,
           max(s.label) FILTER (WHERE s.property = 'title') AS title,
           max(s.label) FILTER (WHERE s.property = 'hierarchyType') AS htype,
           max(s.label) FILTER (WHERE s.property = 'hierarchyPosition') AS pos,
           max(regexp_extract(s.target_uri, '([A-Z0-9]{32})$', 1)) FILTER (WHERE s.property = 'isPartOf') AS parent
    FROM statements s WHERE s.class = 'PhysicalThing' AND s.node_uri IS NOT NULL
    GROUP BY s.obj_id, s.node_uri
),
pt_occ AS (
    SELECT p.node_uri AS unit_id, o.provider_id AS provider, p.pos, p.parent, p.title, p.htype
    FROM pt_rows p JOIN objects o USING (obj_id)
),
pt AS MATERIALIZED (SELECT DISTINCT * FROM pt_occ),
pt_incons AS (
    SELECT unit_id, count(*) AS combos, min(title) AS t1, max(title) AS t2 FROM pt GROUP BY unit_id HAVING count(*) > 1
),
cho AS MATERIALIZED (
    SELECT s.obj_id AS unit_id, any_value(o.provider_id) AS provider,
           max(s.label) FILTER (WHERE s.property = 'hierarchyPosition') AS pos,
           max(regexp_extract(s.target_uri, '([A-Z0-9]{32})$', 1)) FILTER (WHERE s.property = 'isPartOf'
                AND s.value_kind IN ('node_int', 'ext_uri', 'node_ext')) AS parent,
           max(s.label) FILTER (WHERE s.property = 'title') AS title,
           max(s.label) FILTER (WHERE s.property = 'hierarchyType') AS htype
    FROM statements s JOIN objects o USING (obj_id)
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('hierarchyPosition', 'isPartOf', 'title', 'hierarchyType')
    GROUP BY s.obj_id
    HAVING max(s.label) FILTER (WHERE s.property = 'hierarchyPosition') IS NOT NULL
),
units AS (
    SELECT 'pt' AS population, * FROM pt
    UNION ALL SELECT 'cho', unit_id, provider, pos, parent, title, htype FROM cho
),
keyed AS (
    SELECT population, 'provider_pos' AS key_kind, provider || ' | ' || pos AS key, unit_id, title, htype FROM units
    UNION ALL
    SELECT population, 'provider_pos_parent', provider || ' | ' || pos || ' | ' || coalesce(parent, '-'), unit_id, title, htype
    FROM units
),
per_key AS (
    SELECT population, key_kind, key,
           count(DISTINCT title) AS n_title, count(DISTINCT htype) AS n_htype, count(DISTINCT unit_id) AS n_units,
           min(title) AS title_a, max(title) AS title_b, min(htype) AS htype_a, max(htype) AS htype_b
    FROM keyed GROUP BY ALL
)
SELECT population, key_kind,
       count(*) AS keys,
       count(*) FILTER (WHERE n_title > 1) AS keys_multi_title,
       count(*) FILTER (WHERE n_htype > 1) AS keys_multi_htype,
       count(*) FILTER (WHERE n_title > 1 OR n_htype > 1) AS keys_colliding,
       count(*) FILTER (WHERE n_units > 1) AS keys_multi_unit,
       arg_min(key || ' :: ' || title_a || ' <> ' || title_b, key) FILTER (WHERE n_title > 1) AS example_title_collision,
       arg_min(key || ' :: ' || htype_a || ' <> ' || htype_b, key) FILTER (WHERE n_htype > 1) AS example_htype_collision
FROM per_key GROUP BY ALL
UNION ALL
SELECT 'pt', 'pt_node_inconsistent', (SELECT count(DISTINCT unit_id) FROM pt), count(*), NULL, NULL, NULL,
       arg_min(unit_id || ' :: ' || t1 || ' <> ' || t2, unit_id), NULL
FROM pt_incons
ORDER BY population, key_kind;
