-- ([GQ] Slides MOCHO, 2026-12-02): edm:ProvidedCHO -> edm:hasMet -> edm:Event -> crm:P11_had_participant -> edm:Agent
-- -> skos:prefLabel with a role in brackets, here "(Fotograf)".
-- One row per CHO x Event x Agent: obj_id, title, sector, the Event node and its hasType (with the LIDO label from
-- data/reference/lido-event-types.csv), the Agent node (internal ID or external URI, value_kind), its prefLabel, and
-- whether the CHO also reaches that Agent through the creator / contributor shortcut (the path the slide's counts
-- come from) and by which property.
-- Ordered for a readable example: shortcut to the same Agent first, then an Agent with an external URI (GND), then
-- obj_id; 20 candidates. Run from the gemea folder with --root data/analysis.
WITH
agents AS (
    SELECT obj_id, node_uri, min(label) AS pref_label FROM statements
    WHERE class = 'Agent' AND property = 'prefLabel' AND label LIKE '%(Fotograf)%'
    GROUP BY ALL
),
participant AS (
    SELECT p.sector::INTEGER AS sector, p.obj_id, p.node_uri AS event_node, p.target_uri AS agent_node,
           p.value_kind AS agent_value_kind, a.pref_label
    FROM statements p JOIN agents a ON a.obj_id = p.obj_id AND a.node_uri = p.target_uri
    WHERE p.class = 'Event' AND p.property = 'P11_had_participant'
),
met AS (
    SELECT s.obj_id, s.target_uri AS event_node FROM statements s SEMI JOIN participant t ON t.obj_id = s.obj_id
    WHERE s.class = 'ProvidedCHO' AND s.property = 'hasMet'
),
traced AS (
    SELECT t.* FROM participant t SEMI JOIN met m ON m.obj_id = t.obj_id AND m.event_node = t.event_node
),
shortcut AS (
    SELECT s.obj_id, s.target_uri AS agent_node, string_agg(DISTINCT s.property, ', ' ORDER BY s.property) AS props
    FROM statements s SEMI JOIN traced t ON t.obj_id = s.obj_id
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor') AND s.target_uri IS NOT NULL
    GROUP BY ALL
),
ev_type AS (
    SELECT s.obj_id, s.node_uri AS event_node, min(s.target_uri) AS event_type_uri FROM statements s
    SEMI JOIN traced t ON t.obj_id = s.obj_id AND t.event_node = s.node_uri
    WHERE s.class = 'Event' AND s.property = 'hasType'
    GROUP BY ALL
),
lido AS (
    SELECT uri, notation, label_en FROM read_csv('data/reference/lido-event-types.csv', header = true)
),
titles AS (
    SELECT s.obj_id, min(s.label) AS title FROM statements s SEMI JOIN traced t ON t.obj_id = s.obj_id
    WHERE s.class = 'ProvidedCHO' AND s.property = 'title'
    GROUP BY s.obj_id
)
SELECT t.obj_id, ti.title, t.sector, l.sector_label, t.event_node, e.event_type_uri,
       lido.notation || ' ' || lido.label_en AS event_type_lido, t.agent_node, t.agent_value_kind, t.pref_label,
       sc.agent_node IS NOT NULL AS shortcut_same_agent, sc.props AS shortcut_property,
       'https://www.deutsche-digitale-bibliothek.de/item/' || t.obj_id AS ddb_link
FROM traced t
LEFT JOIN titles ti ON ti.obj_id = t.obj_id
LEFT JOIN ev_type e ON e.obj_id = t.obj_id AND e.event_node = t.event_node
LEFT JOIN lido ON lido.uri = e.event_type_uri
LEFT JOIN shortcut sc ON sc.obj_id = t.obj_id AND sc.agent_node = t.agent_node
LEFT JOIN sector_labels l ON l.sector = t.sector
ORDER BY shortcut_same_agent DESC, t.agent_value_kind = 'node_ext' DESC, t.obj_id
LIMIT 20
