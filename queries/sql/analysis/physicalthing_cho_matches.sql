-- physicalthing_cho_matches: pairs of an edm:PhysicalThing (ancestor node inside records) and a ProvidedCHO (its own
-- record) with the same title and hierarchyType, with hierarchyPosition, isPartOf parent and provider on both sides.
-- Agreement on all four means one archival unit under two IDs: graph/mocho would mint two IRIs for it
--. Companion of physicalthing_cho_overlap.sql.
-- Run with --root data/analysis or --root data/analysis_goethe_faust.
WITH pt AS (
    SELECT s.obj_id, s.node_uri,
           max(s.label) FILTER (WHERE s.property = 'title') AS title,
           max(s.label) FILTER (WHERE s.property = 'hierarchyType') AS htype,
           max(s.label) FILTER (WHERE s.property = 'hierarchyPosition') AS pos,
           max(s.target_uri) FILTER (WHERE s.property = 'isPartOf') AS parent
    FROM statements s WHERE s.class = 'PhysicalThing' AND s.node_uri IS NOT NULL GROUP BY ALL
),
cho AS (
    SELECT s.obj_id,
           max(s.label) FILTER (WHERE s.property = 'title') AS title,
           max(s.label) FILTER (WHERE s.property = 'hierarchyType') AS htype,
           max(s.label) FILTER (WHERE s.property = 'hierarchyPosition') AS pos,
           max(coalesce(s.target_uri, s.label)) FILTER (WHERE s.property = 'isPartOf') AS parent
    FROM statements s WHERE s.class = 'ProvidedCHO' GROUP BY ALL
),
pairs AS (
    SELECT p.node_uri AS physicalthing_id, c.obj_id AS cho_record, p.title, p.htype,
           p.pos AS pt_position, c.pos AS cho_position,
           p.parent AS pt_parent, c.parent AS cho_parent,
           min(op.provider_id) AS pt_provider, min(oc.provider_id) AS cho_provider,
           count(DISTINCT p.obj_id) AS records_holding_the_physicalthing,
           min(p.obj_id) AS example_record_below
    FROM pt p JOIN cho c ON c.title = p.title AND c.htype = p.htype
    JOIN objects op ON op.obj_id = p.obj_id
    JOIN objects oc ON oc.obj_id = c.obj_id
    GROUP BY ALL
)
SELECT *, pt_position = cho_position AND pt_provider = cho_provider AS same_unit
FROM pairs ORDER BY title
