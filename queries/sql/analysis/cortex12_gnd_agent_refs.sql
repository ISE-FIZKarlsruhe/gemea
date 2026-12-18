-- 2026-12-14). Run with --root data/analysis.
-- ProvidedCHO creator / contributor values whose target_uri is a GND IRI with an ID, per sector, property, scheme and
-- value_kind: node_ext = the record has a node (Agent) with exactly this IRI; ext_uri = no node in the record.
-- has_agent_other_scheme = values whose record has an Agent node with the same GND ID in the other scheme.
-- Also Agent nodes with a GND node_uri per scheme (section 'agent_node').
WITH ref AS (
    SELECT sector, obj_id, property, value_kind,
           regexp_extract(target_uri, '^(https?)://', 1) AS scheme,
           rtrim(regexp_extract(target_uri, '^https?://d-nb\.info/gnd/(.*)$', 1), '/') AS gnd_id
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('creator', 'contributor') AND target_uri LIKE 'http%://d-nb.info/gnd/%'
),
agent AS (
    SELECT DISTINCT sector, obj_id, regexp_extract(node_uri, '^(https?)://', 1) AS scheme,
           rtrim(regexp_extract(node_uri, '^https?://d-nb\.info/gnd/(.*)$', 1), '/') AS gnd_id
    FROM statements WHERE class = 'Agent' AND node_uri LIKE 'http%://d-nb.info/gnd/%'
)
SELECT 'ref' AS section, r.sector, l.sector_label, r.property, r.scheme, r.value_kind, count(*) AS n_values,
       count(DISTINCT r.obj_id) AS n_records,
       count(*) FILTER (WHERE EXISTS (SELECT 1 FROM agent a WHERE a.obj_id = r.obj_id AND a.gnd_id = r.gnd_id
                                      AND a.scheme <> r.scheme)) AS has_agent_other_scheme
FROM ref r LEFT JOIN sector_labels l USING (sector)
WHERE r.gnd_id <> ''
GROUP BY r.sector, l.sector_label, r.property, r.scheme, r.value_kind
UNION ALL
SELECT 'agent_node', a.sector, l.sector_label, NULL, a.scheme, NULL, count(*), count(DISTINCT a.obj_id), NULL
FROM agent a LEFT JOIN sector_labels l USING (sector) WHERE a.gnd_id <> ''
GROUP BY a.sector, l.sector_label, a.scheme
ORDER BY section DESC, sector, property, scheme, value_kind;
