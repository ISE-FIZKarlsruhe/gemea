-- ddbedm15_agent_duplicates_examples: example records for DDBEDM-15 "one agent several nodes" ([GQ] Slides MOCHO for
-- Same nodes, tokens and criteria as ddbedm15_agent_duplicates.sql (copied CTEs, keep in step).
-- (faust_examples_agent_paths.sql), then 12 others with the fewest content Agent nodes, by obj_id. For each duplicate
-- node: its kind, prefLabel(s), the name key shared with another node, and every statement pointing to it
-- (class.property, with the subject node).
-- Run with --root data/analysis_goethe_faust (or data/analysis).
WITH
nodes AS (
    SELECT DISTINCT sector::INTEGER AS sector, obj_id, node_uri,
           CASE WHEN regexp_matches(node_uri, '^[A-Z0-9]{32}$') THEN 'internal'
                WHEN regexp_matches(node_uri, '^https?://d-nb\.info/gnd/') THEN 'gnd'
                ELSE 'other' END AS kind,
           regexp_extract(node_uri, '^https?://d-nb\.info/gnd/([^/?#\s]+)', 1) AS gnd_id
    FROM statements
    WHERE class = 'Agent' AND node_uri NOT LIKE 'http://www.deutsche-digitale-bibliothek.de/organization/%'
),
labels AS (
    SELECT DISTINCT n.sector, n.obj_id, n.node_uri, n.kind, n.gnd_id,
           array_to_string(list_sort(list_distinct(list_filter(string_split(
               regexp_replace(regexp_replace(replace(strip_accents(lower(s.label)), 'ß', 'ss'),
                              '\([^)]*\)|\[[^\]]*\]', ' ', 'g'), '[^\p{L}\p{N}]+', ' ', 'g'), ' '), x -> x <> ''))), ' ') AS k
    FROM nodes n JOIN statements s ON s.obj_id = n.obj_id AND s.node_uri = n.node_uri
    WHERE s.class = 'Agent' AND s.property = 'prefLabel' AND s.label IS NOT NULL
),
pairs AS (
    SELECT DISTINCT a.sector, a.obj_id,
           CASE WHEN a.kind = 'gnd' AND b.kind = 'gnd' AND a.gnd_id = b.gnd_id THEN 'gnd_same_id'
                WHEN a.kind = 'gnd' AND b.kind = 'gnd' THEN 'name_gnd_gnd'
                WHEN a.kind = 'internal' AND b.kind = 'internal' THEN 'name_int_int'
                WHEN 'internal' IN (a.kind, b.kind) AND 'gnd' IN (a.kind, b.kind) THEN 'name_int_gnd'
                ELSE 'name_other' END AS criterion
    FROM nodes a JOIN nodes b ON b.obj_id = a.obj_id AND a.node_uri < b.node_uri
    WHERE a.kind = 'gnd' AND b.kind = 'gnd' AND a.gnd_id = b.gnd_id
    UNION
    SELECT DISTINCT a.sector, a.obj_id,
           CASE WHEN a.kind = 'gnd' AND b.kind = 'gnd' AND a.gnd_id = b.gnd_id THEN 'gnd_same_id'
                WHEN a.kind = 'gnd' AND b.kind = 'gnd' THEN 'name_gnd_gnd'
                WHEN a.kind = 'internal' AND b.kind = 'internal' THEN 'name_int_int'
                WHEN 'internal' IN (a.kind, b.kind) AND 'gnd' IN (a.kind, b.kind) THEN 'name_int_gnd'
                ELSE 'name_other' END
    FROM labels a JOIN labels b ON b.obj_id = a.obj_id AND a.node_uri < b.node_uri AND a.k = b.k
    WHERE a.k <> ''
),
ex(example, obj_id) AS (VALUES
    ('ex01', 'NEL6FUWBOR4IGNBIWEITW63XM7TWO46L'), ('ex02', 'P5QFMJZ33ZZ2NSSRBAH2LJOCHXRN6PCW'),
    ('ex03', 'GJAFP4CEYCQ6MSM54ENC67MHRC44JRLW'), ('ex04', 'KV77BQLXSZIHTQQ7XI7HBYF3TCAX2GXF'),
    ('ex05', 'P7ETLZKG7UFBRFPMJY3ILURO4TDGMPCO'), ('ex06', 'YUHB35CBB6X6EQECCN2MY2P3SG5XRSBK'),
    ('ex07', '7NBEMRVLI5TBCFODES5X22QRYHRTO6AI')
),
dup_nodes AS (
    SELECT DISTINCT a.obj_id, a.node_uri, a.kind, a.k AS shared_key FROM labels a
    JOIN labels b ON b.obj_id = a.obj_id AND b.node_uri <> a.node_uri AND b.k = a.k
    WHERE a.k <> '' AND NOT (a.kind = 'gnd' AND b.kind = 'gnd')
),
cand AS (
    SELECT d.obj_id, any_value(e.example) AS example, count(DISTINCT n.node_uri) AS n_agent_nodes
    FROM dup_nodes d JOIN nodes n USING (obj_id) LEFT JOIN ex e USING (obj_id)
    GROUP BY d.obj_id
),
picked AS (
    SELECT * FROM (
        SELECT *, row_number() OVER (ORDER BY example IS NULL, example, n_agent_nodes, obj_id) AS pick FROM cand
    ) WHERE example IS NOT NULL OR pick <= (SELECT count(*) FROM cand WHERE example IS NOT NULL) + 12
),
pref AS (
    SELECT s.obj_id, s.node_uri, string_agg(DISTINCT s.label, ' | ') AS pref_labels FROM statements s
    SEMI JOIN picked p ON p.obj_id = s.obj_id
    WHERE s.class = 'Agent' AND s.property = 'prefLabel' GROUP BY s.obj_id, s.node_uri
),
pointers AS (
    SELECT s.obj_id, s.target_uri AS node_uri,
           string_agg(DISTINCT s.class || '.' || s.property || ' (' || coalesce(s.node_uri, '') || ')', '; ') AS pointed_from
    FROM statements s SEMI JOIN picked p ON p.obj_id = s.obj_id
    WHERE s.target_class = 'Agent' GROUP BY s.obj_id, s.target_uri
),
titles AS (
    SELECT s.obj_id, min(s.label) AS title FROM statements s SEMI JOIN picked p ON p.obj_id = s.obj_id
    WHERE s.class = 'ProvidedCHO' AND s.property = 'title' GROUP BY s.obj_id
)
SELECT p.pick, p.example, d.obj_id, t.title, n.sector, d.shared_key, d.kind, d.node_uri, pr.pref_labels,
       po.pointed_from, 'https://www.deutsche-digitale-bibliothek.de/item/' || d.obj_id AS ddb_link
FROM dup_nodes d JOIN picked p USING (obj_id)
JOIN (SELECT DISTINCT obj_id, sector FROM nodes) n USING (obj_id)
LEFT JOIN titles t USING (obj_id)
LEFT JOIN pref pr ON pr.obj_id = d.obj_id AND pr.node_uri = d.node_uri
LEFT JOIN pointers po ON po.obj_id = d.obj_id AND po.node_uri = d.node_uri
ORDER BY p.pick, d.shared_key, d.kind, d.node_uri
