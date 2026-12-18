-- physicalthing_cho_overlap: whether an edm:PhysicalThing (archival ancestor node inside a record) is also a ProvidedCHO
-- PhysicalThing one IRI per ID, CHO <GEMEA_BASE><obj_id>). Three checks:
--   id_is_record     PhysicalThing ID equals an obj_id (in the root, and in the full corpus objects of data/analysis)
--   parent_is_record the item URI a PhysicalThing points to with isPartOf is a record (root / corpus)
--   title_htype      a ProvidedCHO in the root has the same title and hierarchyType as the PhysicalThing (different ID)
-- Run with --root data/analysis_goethe_faust from the gemea folder (reads data/analysis/objects for the corpus check).
WITH pt AS (
    SELECT obj_id, node_uri,
           max(label) FILTER (WHERE property = 'title') AS title,
           max(label) FILTER (WHERE property = 'hierarchyType') AS htype,
           max(regexp_extract(target_uri, 'item/([A-Z0-9]{32})', 1)) FILTER (WHERE property = 'isPartOf') AS parent
    FROM statements WHERE class = 'PhysicalThing' AND node_uri IS NOT NULL GROUP BY ALL
),
ids AS (SELECT DISTINCT node_uri, title, htype FROM pt),
parents AS (SELECT DISTINCT parent FROM pt WHERE parent IS NOT NULL AND parent <> ''),
corpus AS (SELECT obj_id FROM read_parquet('data/analysis/objects/*/*.parquet', hive_partitioning = true)),
cho AS (
    SELECT obj_id,
           max(label) FILTER (WHERE property = 'title') AS title,
           max(label) FILTER (WHERE property = 'hierarchyType') AS htype
    FROM statements WHERE class = 'ProvidedCHO' AND property IN ('title', 'hierarchyType') GROUP BY ALL
),
title_match AS (
    SELECT DISTINCT i.node_uri, c.obj_id
    FROM ids i JOIN cho c ON c.title = i.title AND c.htype = i.htype
)
SELECT 'physicalthing_ids' AS check_name, count(*) AS n, NULL::VARCHAR AS example FROM ids
UNION ALL SELECT 'id_is_record_in_root', count(*), min(node_uri) FROM ids SEMI JOIN objects o ON o.obj_id = ids.node_uri
UNION ALL SELECT 'id_is_record_in_corpus', count(*), min(node_uri) FROM ids SEMI JOIN corpus c ON c.obj_id = ids.node_uri
UNION ALL SELECT 'parent_records', count(*), min(parent) FROM parents
UNION ALL SELECT 'parent_is_record_in_root', count(*), min(parent) FROM parents SEMI JOIN objects o ON o.obj_id = parents.parent
UNION ALL SELECT 'parent_is_record_in_corpus', count(*), min(parent) FROM parents SEMI JOIN corpus c ON c.obj_id = parents.parent
UNION ALL SELECT 'title_htype_match_ids', count(DISTINCT node_uri), min(node_uri || ' = ' || obj_id) FROM title_match
UNION ALL SELECT 'title_htype_match_records', count(DISTINCT obj_id), NULL FROM title_match
