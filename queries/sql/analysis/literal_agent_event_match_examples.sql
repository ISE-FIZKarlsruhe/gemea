-- 2026-12-03). Literal-only creator / contributor / dcPublisher values whose comma-order-normalised text equals the
-- prefLabel of a GND Agent node of the same record that is a P11_had_participant of one of the record's hasMet events.
-- Columns: record, sector, title, property, literal, match level, GND Agent IRI and prefLabel, event node, event type
-- (LIDO label). Always includes B47M3IHFLRLSHMVTH5AST6WZ265LX2XF,
-- then up to 3 records per sector picked by hash(obj_id). Run with --root data/analysis or data/analysis_goethe_faust.
WITH
lit AS (
    SELECT DISTINCT sector::INTEGER AS sector, obj_id, property, trim(label) AS literal
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('creator', 'contributor', 'dcPublisher')
      AND value_kind = 'literal' AND label IS NOT NULL AND trim(label) <> ''
),
lit_objs AS (SELECT DISTINCT obj_id FROM lit),
ev AS (
    SELECT DISTINCT m.obj_id, p.node_uri AS event_node, p.target_uri AS agent_uri
    FROM statements m
    JOIN lit_objs USING (obj_id)
    JOIN statements p ON p.obj_id = m.obj_id AND p.class = 'Event' AND p.node_uri = m.target_uri
                         AND p.property = 'P11_had_participant'
    WHERE m.class = 'ProvidedCHO' AND m.property = 'hasMet' AND regexp_matches(p.target_uri, '^https?://d-nb\.info/gnd/')
),
agents AS (
    SELECT DISTINCT e.obj_id, e.event_node, e.agent_uri, trim(a.label) AS plabel
    FROM ev e JOIN statements a ON a.obj_id = e.obj_id AND a.class = 'Agent' AND a.node_uri = e.agent_uri
                                  AND a.property = 'prefLabel' AND a.label IS NOT NULL
),
lido AS (
    SELECT uri, notation || ' ' || label_en AS lido_label FROM read_csv('data/reference/lido-event-types.csv', header = true)
),
ev_types AS (
    SELECT s.obj_id, s.node_uri, string_agg(DISTINCT coalesce(l.lido_label, s.target_uri), ' | ') AS event_type
    FROM statements s JOIN (SELECT DISTINCT obj_id FROM ev) USING (obj_id) LEFT JOIN lido l ON l.uri = s.target_uri
    WHERE s.class = 'Event' AND s.property = 'hasType' GROUP BY ALL
),
cmp AS (
    SELECT l.*, a.event_node, a.agent_uri, a.plabel,
           CASE WHEN l.literal = a.plabel THEN 'exact' ELSE 'comma_order' END AS match_level
    FROM lit l JOIN agents a ON a.obj_id = l.obj_id
    WHERE l.literal = a.plabel
       OR (SELECT CASE WHEN strpos(x, ',') > 0
                       THEN trim(substr(x, strpos(x, ',') + 1)) || ' ' || trim(substr(x, 1, strpos(x, ',') - 1))
                       ELSE x END FROM (SELECT regexp_replace(lower(l.literal), '\s+', ' ', 'g') AS x))
        = (SELECT CASE WHEN strpos(x, ',') > 0
                       THEN trim(substr(x, strpos(x, ',') + 1)) || ' ' || trim(substr(x, 1, strpos(x, ',') - 1))
                       ELSE x END FROM (SELECT regexp_replace(lower(a.plabel), '\s+', ' ', 'g') AS x))
),
picked AS (
    SELECT obj_id FROM (
        SELECT obj_id, sector, row_number() OVER (PARTITION BY sector ORDER BY hash(obj_id)) AS rn
        FROM (SELECT DISTINCT obj_id, sector FROM cmp)
    ) WHERE rn <= 3 OR obj_id = 'B47M3IHFLRLSHMVTH5AST6WZ265LX2XF'
),
titles AS (
    SELECT obj_id, min(label) AS title FROM statements JOIN picked USING (obj_id)
    WHERE class = 'ProvidedCHO' AND property = 'title' GROUP BY obj_id
)
SELECT c.obj_id, 'https://www.deutsche-digitale-bibliothek.de/item/' || c.obj_id AS ddb_url, c.sector, t.title,
       c.property, c.literal, c.match_level, c.agent_uri AS gnd_agent, c.plabel AS agent_preflabel,
       c.event_node, et.event_type
FROM cmp c JOIN picked USING (obj_id)
LEFT JOIN titles t USING (obj_id)
LEFT JOIN ev_types et ON et.obj_id = c.obj_id AND et.node_uri = c.event_node
ORDER BY c.obj_id <> 'B47M3IHFLRLSHMVTH5AST6WZ265LX2XF', c.sector, c.obj_id, c.property, c.event_node
