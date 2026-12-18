-- 2026-12-02; follow-up to part_whole_by_sector.sql, which found 22,371 s5 records with isPartOf).
-- One row per child media type x target URI shape (scheme + host + first path segment), with statements, records,
-- distinct targets,
-- whether the target is itself a DDB item of the corpus (object-to-object part-whole), and one example record, target
-- and title. Run with --root data/analysis.
WITH
pp AS (
    SELECT obj_id, target_uri, label FROM statements
    WHERE sector::INTEGER = 5 AND class = 'ProvidedCHO' AND property = 'isPartOf'
),
items AS (SELECT obj_id FROM objects),
shaped AS (
    SELECT pp.*, o.mediatype, regexp_extract(target_uri, '^(https?://[^/]+/[^/]*)') AS target_shape,
           regexp_extract(target_uri, '/item/([A-Z0-9]{32})$', 1) AS target_item
    FROM pp JOIN objects o USING (obj_id)
),
titles AS (
    SELECT s.obj_id, min(s.label) AS title FROM statements s SEMI JOIN pp USING (obj_id)
    WHERE s.class = 'ProvidedCHO' AND s.property = 'title' GROUP BY s.obj_id
)
SELECT sh.mediatype, ml.mediatype_label, sh.target_shape, count(*) AS n_statements, count(DISTINCT sh.obj_id) AS n_records,
       count(DISTINCT sh.target_uri) AS n_distinct_targets,
       count(DISTINCT sh.target_uri) FILTER (WHERE i.obj_id IS NOT NULL) AS n_targets_in_corpus,
       min(sh.obj_id) AS example_obj_id, min_by(sh.target_uri, sh.obj_id) AS example_target,
       min_by(t.title, sh.obj_id) AS example_title
FROM shaped sh
LEFT JOIN items i ON i.obj_id = sh.target_item
LEFT JOIN titles t ON t.obj_id = sh.obj_id
LEFT JOIN mediatype_labels ml ON ml.mediatype = sh.mediatype
GROUP BY sh.mediatype, ml.mediatype_label, sh.target_shape
ORDER BY n_statements DESC
