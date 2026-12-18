-- 2026-12-16). Run with --root data/analysis. Rule of goethe_faust_cortex07_shacl_diff.sql (643fb76), both forms:
--   bare_prefix      value is http(s)://d-nb.info/gnd with or without the trailing slash (surrounding blanks allowed)
--   prefix_blank_id  value is the prefix + blank(s) + more text ("http://d-nb.info/gnd/ 122269071"), which the GeMeA
--                    transform emitter cuts at the blank, leaving the bare prefix (CORTEX-08 in the cortex counts)
-- Columns checked: target_uri and label (values, counted per statement) and node_uri (nodes, counted per distinct
-- record x node: an Agent node's IRI repeats on each of its statements).
-- records = distinct obj_id with at least one hit of that form (values or nodes); records_any_form = either form.
WITH cand AS (
    SELECT sector::VARCHAR AS sector, obj_id, node_uri, target_uri, label
    FROM statements
    WHERE target_uri LIKE '%d-nb.info/gnd%' OR label LIKE '%d-nb.info/gnd%' OR node_uri LIKE '%d-nb.info/gnd%'
),
hits AS (
    SELECT sector, obj_id, 'value' AS what, NULL AS node, v AS val FROM cand, LATERAL (VALUES (target_uri), (label)) t(v)
    WHERE v LIKE '%d-nb.info/gnd%'
    UNION ALL
    SELECT DISTINCT sector, obj_id, 'node', node_uri, node_uri FROM cand WHERE node_uri LIKE '%d-nb.info/gnd%'
),
cls AS (
    SELECT sector, obj_id, what,
           CASE WHEN regexp_matches(val, '^\s*https?://d-nb\.info/gnd/?\s*$') THEN 'bare_prefix'
                WHEN regexp_matches(val, '^\s*https?://d-nb\.info/gnd/?\s+\S') THEN 'prefix_blank_id' END AS form
    FROM hits
),
f AS (SELECT * FROM cls WHERE form IS NOT NULL),
per AS (
    SELECT sector, form,
           count(*) FILTER (WHERE what = 'value') AS n_values,
           count(*) FILTER (WHERE what = 'node') AS n_nodes,
           count(DISTINCT obj_id) AS n_records,
           min(obj_id) AS example_obj_id
    FROM f GROUP BY GROUPING SETS ((sector, form), (form))
),
anyf AS (SELECT sector, count(DISTINCT obj_id) AS n FROM f GROUP BY GROUPING SETS ((sector), ())),
tot AS (SELECT sector::VARCHAR AS sector, count(*) AS n FROM objects GROUP BY GROUPING SETS ((sector), ()))
SELECT t.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = t.sector), 'All') AS sector_label,
       fm.form, coalesce(p.n_values, 0) AS n_values, coalesce(p.n_nodes, 0) AS n_nodes,
       coalesce(p.n_records, 0) AS n_records, t.n AS sector_records,
       round(100.0 * coalesce(p.n_records, 0) / t.n, 3) AS pct_records,
       coalesce(a.n, 0) AS records_any_form, p.example_obj_id
FROM tot t CROSS JOIN (VALUES ('bare_prefix'), ('prefix_blank_id')) fm(form)
LEFT JOIN per p ON p.sector IS NOT DISTINCT FROM t.sector AND p.form = fm.form
LEFT JOIN anyf a ON a.sector IS NOT DISTINCT FROM t.sector
ORDER BY t.sector::BIGINT NULLS LAST, fm.form;
