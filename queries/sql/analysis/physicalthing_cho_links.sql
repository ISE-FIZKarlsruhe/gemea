-- physicalthing_cho_links: PhysicalThing -> CHO link table for gemea draft 18 (#20;
-- point 2; read by the transform flag --pt-cho-links, which takes status 'linked' rows only).
-- 2026-12-15: five-field key plus an 'ambiguous' status. Full corpus: run with --root data/analysis.
-- Key check behind it: physicalthing_match_key_check.sql (hierarchyPosition alone is not unique, even per parent).
-- A pair = an edm:PhysicalThing unit (distinct node_uri; its copies in all records agree on the five fields) and a
-- ProvidedCHO that agree exactly on all five: title, hierarchyType, hierarchyPosition, provider (provider_id of the
-- holding record / of the CHO's record) and isPartOf parent (as a bare 32-character id).
-- status: linked = the PhysicalThing has exactly one candidate CHO and that CHO exactly one candidate PhysicalThing;
-- ambiguous otherwise (one row per candidate). Both ids must match ^[A-Z0-9]{32}$ (others are left out).
-- Columns: physicalthing_id, cho_id, status, title, hierarchy_type, hierarchy_position, provider_id, parent_id,
-- n_cho_candidates, n_pt_candidates, sector (of the CHO record).
WITH pt_rows AS (
    SELECT s.obj_id, s.node_uri,
           max(s.label) FILTER (WHERE s.property = 'title') AS title,
           max(s.label) FILTER (WHERE s.property = 'hierarchyType') AS htype,
           max(s.label) FILTER (WHERE s.property = 'hierarchyPosition') AS pos,
           max(regexp_extract(s.target_uri, '([A-Z0-9]{32})$', 1)) FILTER (WHERE s.property = 'isPartOf') AS parent
    FROM statements s WHERE s.class = 'PhysicalThing' AND regexp_matches(s.node_uri, '^[A-Z0-9]{32}$')
    GROUP BY s.obj_id, s.node_uri
),
pt AS MATERIALIZED (
    SELECT DISTINCT p.node_uri AS pt_id, o.provider_id AS provider, p.pos, p.parent, p.title, p.htype
    FROM pt_rows p JOIN objects o USING (obj_id)
    WHERE p.title IS NOT NULL AND p.htype IS NOT NULL AND p.pos IS NOT NULL AND p.parent IS NOT NULL
),
cho AS MATERIALIZED (
    SELECT s.obj_id AS cho_id, any_value(o.provider_id) AS provider, any_value(o.sector) AS sector,
           max(s.label) FILTER (WHERE s.property = 'hierarchyPosition') AS pos,
           max(regexp_extract(s.target_uri, '([A-Z0-9]{32})$', 1)) FILTER (WHERE s.property = 'isPartOf'
                AND s.value_kind IN ('node_int', 'ext_uri', 'node_ext')) AS parent,
           max(s.label) FILTER (WHERE s.property = 'title') AS title,
           max(s.label) FILTER (WHERE s.property = 'hierarchyType') AS htype
    FROM statements s JOIN objects o USING (obj_id)
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('hierarchyPosition', 'isPartOf', 'title', 'hierarchyType')
      AND regexp_matches(s.obj_id, '^[A-Z0-9]{32}$')
    GROUP BY s.obj_id
    HAVING max(s.label) FILTER (WHERE s.property = 'hierarchyPosition') IS NOT NULL
),
cand AS (
    SELECT p.pt_id, c.cho_id, p.title, p.htype, p.pos, p.provider, p.parent, c.sector
    FROM pt p JOIN cho c
      ON c.title = p.title AND c.htype = p.htype AND c.pos = p.pos AND c.provider = p.provider AND c.parent = p.parent
),
counted AS (
    SELECT *, count(*) OVER (PARTITION BY pt_id) AS n_cho, count(*) OVER (PARTITION BY cho_id) AS n_pt FROM cand
)
SELECT pt_id AS physicalthing_id, cho_id,
       CASE WHEN n_cho = 1 AND n_pt = 1 THEN 'linked' ELSE 'ambiguous' END AS status,
       title, htype AS hierarchy_type, pos AS hierarchy_position, provider AS provider_id, parent AS parent_id,
       n_cho AS n_cho_candidates, n_pt AS n_pt_candidates, sector
FROM counted
ORDER BY status DESC, physicalthing_id, cho_id;
