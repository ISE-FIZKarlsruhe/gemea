-- ddbedm15_agent_duplicates: DDBEDM-15 "one agent several nodes" (CN2 extensional conciseness), counted: records in
-- which two or more different Agent nodes denote the same agent.
-- Scope: content Agent nodes, i.e. every Agent node except the DDB organisation nodes
-- (http://www.deutsche-digitale-bibliothek.de/organization/…: data provider, aggregator, isPartOf). Node kinds:
-- internal (32-character DDB ID), gnd (d-nb.info/gnd/…, http or https), other external IRI.
-- Criteria, per pair of different nodes in one record (each counted on its own; a record can meet several):
--   gnd_same_id    two GND nodes whose IRIs differ but name the same GND ID (e.g. http:// vs https://d-nb.info/gnd/X);
--   name_int_int   two internal nodes with the same name;
--   name_int_gnd   an internal node and a GND node with the same name (the internal node duplicates a linked one);
--   name_gnd_gnd   two GND nodes with different GND IDs and the same name: homonyms or GND duplicates, so NOT
--                  necessarily one agent; reported for context, left out of any_same_agent;
--   any_same_agent records meeting gnd_same_id, name_int_int or name_int_gnd (or name with another external IRI).
-- Same name = equal token sets of any prefLabel of the two nodes, with the tokens of ddbedm14_conflict.sql (parts in
-- round or square brackets dropped, lower-cased, accents stripped, ß = ss, split on non-letters/digits), so word order
-- and life dates or roles in brackets do not matter ("Goethe, Johann Wolfgang von" = "Johann Wolfgang von Goethe").
-- Equality, not the containment test of ddbedm14_conflict: inside one record, containment would make "Mann" equal to
-- both "Mann, Thomas" and "Mann, Heinrich". Empty token sets never match.
-- Shares: of all records, and of records with at least two content Agent nodes. One row per sector x criterion, plus
-- sector 0 = all sectors. Run with --root data/analysis_goethe_faust or data/analysis.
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
hits AS (
    SELECT sector, obj_id, criterion FROM pairs
    UNION
    SELECT sector, obj_id, 'any_same_agent' FROM pairs WHERE criterion <> 'name_gnd_gnd'
),
sizes AS (
    SELECT o.sector::INTEGER AS sector, count(*) AS n_records,
           count(*) FILTER (WHERE coalesce(c.n_nodes, 0) >= 2) AS n_records_2plus_agents
    FROM objects o LEFT JOIN (SELECT obj_id, count(*) AS n_nodes FROM nodes GROUP BY obj_id) c USING (obj_id)
    GROUP BY 1
),
criteria(criterion, ord) AS (VALUES ('any_same_agent', 1), ('gnd_same_id', 2), ('name_int_int', 3),
                                    ('name_int_gnd', 4), ('name_other', 5), ('name_gnd_gnd', 6)),
grid AS (
    SELECT z.sector, z.n_records, z.n_records_2plus_agents, c.criterion, c.ord,
           count(h.obj_id) AS n_records_affected
    FROM sizes z CROSS JOIN criteria c
    LEFT JOIN hits h ON h.sector = z.sector AND h.criterion = c.criterion
    GROUP BY ALL
),
with_total AS (
    SELECT * FROM grid
    UNION ALL
    SELECT 0, sum(n_records), sum(n_records_2plus_agents), criterion, ord, sum(n_records_affected)
    FROM grid GROUP BY criterion, ord
)
SELECT t.sector, coalesce(l.sector_label, 'All sectors') AS sector_label, t.criterion, t.n_records_affected,
       t.n_records, t.n_records_2plus_agents,
       round(100.0 * t.n_records_affected / t.n_records, 3) AS pct_of_records,
       round(100.0 * t.n_records_affected / nullif(t.n_records_2plus_agents, 0), 3) AS pct_of_records_2plus_agents
FROM with_total t LEFT JOIN sector_labels l ON l.sector = t.sector
ORDER BY t.sector, t.ord
