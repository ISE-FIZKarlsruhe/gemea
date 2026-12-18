-- 2026-12-02), to pick the example for the Agent Roles graph trace.
-- path shortcut: each ProvidedCHO creator / contributor value, its value kind (literal, node_ext = external URI,
--   node_int = internal Agent node), target and name (the linked Agent's prefLabel where there is one, else the
--   literal); path event: each CHO hasMet -> Event (hasType with LIDO label) -> P11_had_participant -> Agent (prefLabel).
-- has_role: the name has a bracketed part with a letter in it (a role such as "(Fotograf)", not only dates).
-- Run with --root data/analysis (full corpus) or the Goethe-Faust layer.
WITH
ex(example, obj_id) AS (VALUES
    ('ex01', 'NEL6FUWBOR4IGNBIWEITW63XM7TWO46L'), ('ex02', 'P5QFMJZ33ZZ2NSSRBAH2LJOCHXRN6PCW'),
    ('ex03', 'GJAFP4CEYCQ6MSM54ENC67MHRC44JRLW'), ('ex04', 'KV77BQLXSZIHTQQ7XI7HBYF3TCAX2GXF'),
    ('ex05', 'P7ETLZKG7UFBRFPMJY3ILURO4TDGMPCO'), ('ex06', 'YUHB35CBB6X6EQECCN2MY2P3SG5XRSBK'),
    ('ex07', '7NBEMRVLI5TBCFODES5X22QRYHRTO6AI')
),
st AS (
    SELECT e.example, s.* FROM statements s JOIN ex e USING (obj_id)
),
agent_names AS (
    SELECT obj_id, node_uri, min(label) AS pref_label FROM st WHERE class = 'Agent' AND property = 'prefLabel'
    GROUP BY ALL
),
lido AS (
    SELECT uri, notation || ' ' || label_en AS lido_label FROM read_csv('data/reference/lido-event-types.csv', header = true)
),
ev_types AS (
    SELECT s.obj_id, s.node_uri, string_agg(DISTINCT coalesce(l.lido_label, s.target_uri), ' | ') AS event_type
    FROM st s LEFT JOIN lido l ON l.uri = s.target_uri
    WHERE s.class = 'Event' AND s.property = 'hasType' GROUP BY ALL
),
shortcut AS (
    SELECT s.example, s.obj_id, 'shortcut' AS path, s.property, NULL AS event_node, NULL AS event_type,
           s.value_kind, s.target_uri AS agent, coalesce(a.pref_label, s.label) AS name
    FROM st s LEFT JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')
),
event_path AS (
    SELECT m.example, m.obj_id, 'event' AS path, 'hasMet > P11_had_participant' AS property, m.target_uri AS event_node,
           t.event_type, p.value_kind, p.target_uri AS agent, coalesce(a.pref_label, p.label) AS name
    FROM st m
    LEFT JOIN st p ON p.obj_id = m.obj_id AND p.class = 'Event' AND p.node_uri = m.target_uri
                      AND p.property = 'P11_had_participant'
    LEFT JOIN ev_types t ON t.obj_id = m.obj_id AND t.node_uri = m.target_uri
    LEFT JOIN agent_names a ON a.obj_id = p.obj_id AND a.node_uri = p.target_uri
    WHERE m.class = 'ProvidedCHO' AND m.property = 'hasMet'
),
titles AS (
    SELECT obj_id, min(label) AS title FROM st WHERE class = 'ProvidedCHO' AND property = 'title' GROUP BY obj_id
),
sectors AS (
    SELECT DISTINCT obj_id, sector::INTEGER AS sector FROM st
)
SELECT e.example, e.obj_id, t.title, c.sector, u.path, u.property, u.event_node, u.event_type, u.value_kind, u.agent,
       u.name, coalesce(regexp_matches(u.name, '\([^()]*[[:alpha:]][^()]*\)'), false) AS has_role
FROM ex e
LEFT JOIN (SELECT * FROM shortcut UNION ALL SELECT * FROM event_path) u USING (example, obj_id)
LEFT JOIN titles t USING (obj_id)
LEFT JOIN sectors c USING (obj_id)
ORDER BY e.example, u.path DESC, u.property, u.event_node, u.name
