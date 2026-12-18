-- goethe_faust_physicalthing_cho_links_summary: Goethe-Faust copy of physicalthing_cho_links_summary.sql (reads the
-- subset link table; run with --root data/analysis_goethe_faust --out-dir data/processed/analysis_goethe_faust). Step 3 of the PhysicalThing -> CHO link table (gemea draft 18, #20): counts of
-- physicalthing_cho_links_20261215.csv per sector x hierarchyType and status, the 10 Goethe-Faust pairs of
-- analysis_goethe_faust/physicalthing_cho_matches_20261129.csv checked against the full corpus, and the self-link
-- check.
-- part = 'count':      sector x hierarchy_type x status: rows, distinct physicalthing_id, distinct cho_id (+ All).
-- part = 'goethe_faust': per pair: in_link_table (status or 'absent'), pt_in_corpus (PhysicalThing node present),
--                       cho_in_corpus (record present), and the full-corpus five fields of both sides when present.
-- part = 'self_link':  linked rows whose cho_id record holds the PhysicalThing itself, and rows with
--                       physicalthing_id = cho_id (both should be 0).
WITH links AS (
    SELECT * FROM read_csv_auto('data/processed/analysis_goethe_faust/physicalthing_cho_links_20261215.csv', all_varchar = true)
),
counts AS (
    SELECT 'count' AS part, coalesce(sector, 'All') AS sector, coalesce(hierarchy_type, 'All') AS hierarchy_type,
           status, count(*) AS n_rows, count(DISTINCT physicalthing_id) AS n_physicalthings,
           count(DISTINCT cho_id) AS n_chos
    FROM links GROUP BY GROUPING SETS ((sector, hierarchy_type, status), (status))
),
gf AS (
    SELECT physicalthing_id, cho_record AS cho_id
    FROM read_csv_auto('data/processed/analysis_goethe_faust/physicalthing_cho_matches_20261129.csv', all_varchar = true)
),
gf_pt AS (
    SELECT s.node_uri AS physicalthing_id, any_value(o.provider_id) AS provider,
           max(s.label) FILTER (WHERE s.property = 'title') AS title,
           max(s.label) FILTER (WHERE s.property = 'hierarchyType') AS htype,
           max(s.label) FILTER (WHERE s.property = 'hierarchyPosition') AS pos,
           max(regexp_extract(s.target_uri, '([A-Z0-9]{32})$', 1)) FILTER (WHERE s.property = 'isPartOf') AS parent
    FROM statements s JOIN objects o USING (obj_id) SEMI JOIN gf g ON g.physicalthing_id = s.node_uri
    WHERE s.class = 'PhysicalThing' GROUP BY s.node_uri
),
gf_cho AS (
    SELECT s.obj_id AS cho_id, any_value(o.provider_id) AS provider,
           max(s.label) FILTER (WHERE s.property = 'title') AS title,
           max(s.label) FILTER (WHERE s.property = 'hierarchyType') AS htype,
           max(s.label) FILTER (WHERE s.property = 'hierarchyPosition') AS pos,
           max(regexp_extract(s.target_uri, '([A-Z0-9]{32})$', 1)) FILTER (WHERE s.property = 'isPartOf'
                AND s.value_kind IN ('node_int', 'ext_uri', 'node_ext')) AS parent
    FROM statements s JOIN objects o USING (obj_id) SEMI JOIN gf g ON g.cho_id = s.obj_id
    WHERE s.class = 'ProvidedCHO' GROUP BY s.obj_id
),
gf_out AS (
    SELECT 'goethe_faust' AS part, g.physicalthing_id, g.cho_id, coalesce(l.status, 'absent') AS in_link_table,
           p.physicalthing_id IS NOT NULL AS pt_in_corpus,
           EXISTS (SELECT 1 FROM objects o WHERE o.obj_id = g.cho_id) AS cho_in_corpus,
           concat_ws(' | ', p.provider, p.pos, p.parent, p.htype, p.title) AS pt_fields,
           concat_ws(' | ', c.provider, c.pos, c.parent, c.htype, c.title) AS cho_fields
    FROM gf g
    LEFT JOIN links l ON l.physicalthing_id = g.physicalthing_id AND l.cho_id = g.cho_id
    LEFT JOIN gf_pt p ON p.physicalthing_id = g.physicalthing_id
    LEFT JOIN gf_cho c ON c.cho_id = g.cho_id
),
holding AS (
    SELECT DISTINCT s.obj_id, s.node_uri FROM statements s
    SEMI JOIN links l ON l.cho_id = s.obj_id
    WHERE s.class = 'PhysicalThing'
),
self AS (
    SELECT 'self_link' AS part,
           count(*) FILTER (WHERE h.obj_id IS NOT NULL) AS cho_record_holds_its_physicalthing,
           count(*) FILTER (WHERE l.physicalthing_id = l.cho_id) AS same_id
    FROM links l LEFT JOIN holding h ON h.obj_id = l.cho_id AND h.node_uri = l.physicalthing_id
    WHERE l.status = 'linked'
)
SELECT part, sector, hierarchy_type, status, n_rows, n_physicalthings, n_chos,
       NULL AS physicalthing_id, NULL AS cho_id, NULL AS in_link_table, NULL::BOOLEAN AS pt_in_corpus,
       NULL::BOOLEAN AS cho_in_corpus, NULL AS pt_fields, NULL AS cho_fields
FROM counts
UNION ALL
SELECT part, NULL, NULL, NULL, NULL, NULL, NULL, physicalthing_id, cho_id, in_link_table, pt_in_corpus, cho_in_corpus,
       pt_fields, cho_fields
FROM gf_out
UNION ALL
SELECT part, NULL, NULL, 'linked', cho_record_holds_its_physicalthing, same_id, NULL, NULL, NULL,
       'n_rows = cho record holds its PhysicalThing; n_physicalthings = same id', NULL, NULL, NULL, NULL
FROM self
ORDER BY part, sector NULLS FIRST, hierarchy_type, status, physicalthing_id;
