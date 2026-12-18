-- ddbedm_issue_examples: the raw values of one readable example record per DDB-EDM structural issue, exactly as
-- Definitions as in ddbedm_issue_records.sql. Examples chosen by hand for a readable title:
--   DDBEDM-06 23KUA5NVHEDNAAG277H7UQJ4NTADQ5SN "Westfälischer Merkur" (record inspected in structural-inventory):
--             the dangling hasMet token, the hasMet that does reach an Event, and that Event's type
--   DDBEDM-10 XZDFAY56AWY5KLXUQO5LBLRUN4VISHCW "Faust. Erster Theil" Fausts Fassritt: the CHO's hasMet and the
--             statements of the Event node it does not point to
--   DDBEDM-14 2232SHIEGSHBLDSJUZF4PL53QYCFXSUX "Goethe und die bildende Kunst" (also in the Goethe-Faust subset):
--             the agent reached by CHO creator/contributor and by hasMet -> Event -> P11_had_participant,
--             with the Agent node's prefLabel
-- One row per value: defect, obj_id, title, role, subject class and node ID, field path, label, target.
-- Run with --root data/analysis.
WITH
ex(defect, obj_id) AS (
    VALUES ('DDBEDM-06', '23KUA5NVHEDNAAG277H7UQJ4NTADQ5SN'), ('DDBEDM-10', 'XZDFAY56AWY5KLXUQO5LBLRUN4VISHCW'),
           ('DDBEDM-14', '2232SHIEGSHBLDSJUZF4PL53QYCFXSUX')
),
st AS (
    SELECT e.defect, s.* FROM statements s JOIN ex e USING (obj_id)
),
met AS (
    SELECT defect, obj_id, target_uri FROM st WHERE class = 'ProvidedCHO' AND property = 'hasMet'
),
-- DDBEDM-14: agents on both paths of the example record
canon AS (
    SELECT p.* FROM st p SEMI JOIN met m ON m.obj_id = p.obj_id AND m.target_uri = p.node_uri
    WHERE p.defect = 'DDBEDM-14' AND p.class = 'Event' AND p.property = 'P11_had_participant'
),
shared AS (
    SELECT DISTINCT s.target_uri AS agent FROM st s JOIN canon c ON c.target_uri = s.target_uri
    WHERE s.defect = 'DDBEDM-14' AND s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')
),
rows AS (
    SELECT defect, obj_id, CASE WHEN value_kind IN ('dangling_id', 'ext_uri') THEN 'hasMet token, no node'
                                ELSE 'hasMet to an Event node' END AS role,
           class, node_uri, json_path, value_kind, label, target_uri, 1 AS ord
    FROM st WHERE defect = 'DDBEDM-06' AND class = 'ProvidedCHO' AND property = 'hasMet'
    UNION ALL
    SELECT defect, obj_id, 'the linked Event', class, node_uri, json_path, value_kind, label, target_uri, 2
    FROM st WHERE defect = 'DDBEDM-06' AND class = 'Event'
    UNION ALL
    SELECT defect, obj_id, 'hasMet (all of them)', class, node_uri, json_path, value_kind, label, target_uri, 1
    FROM st WHERE defect = 'DDBEDM-10' AND class = 'ProvidedCHO' AND property = 'hasMet'
    UNION ALL
    SELECT s.defect, s.obj_id, CASE WHEN m.target_uri IS NULL THEN 'Event no hasMet points to' ELSE 'linked Event' END,
           s.class, s.node_uri, s.json_path, s.value_kind, s.label, s.target_uri, CASE WHEN m.target_uri IS NULL THEN 2 ELSE 3 END
    FROM st s LEFT JOIN met m ON m.obj_id = s.obj_id AND m.target_uri = s.node_uri
    WHERE s.defect = 'DDBEDM-10' AND s.class = 'Event'
    UNION ALL
    SELECT s.defect, s.obj_id, 'shortcut path: CHO -> Agent', s.class, s.node_uri, s.json_path, s.value_kind, s.label,
           s.target_uri, 1
    FROM st s SEMI JOIN shared a ON a.agent = s.target_uri
    WHERE s.defect = 'DDBEDM-14' AND s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')
    UNION ALL
    SELECT m.defect, m.obj_id, 'canonical path, step 1: CHO hasMet -> Event', s.class, s.node_uri, s.json_path,
           s.value_kind, s.label, s.target_uri, 2
    FROM st s JOIN met m ON m.obj_id = s.obj_id AND m.target_uri = s.target_uri
    SEMI JOIN (SELECT c.node_uri FROM canon c JOIN shared a ON a.agent = c.target_uri) e ON e.node_uri = s.target_uri
    WHERE s.defect = 'DDBEDM-14' AND s.class = 'ProvidedCHO' AND s.property = 'hasMet'
    UNION ALL
    SELECT c.defect, c.obj_id, 'canonical path, step 2: Event P11_had_participant -> Agent', c.class, c.node_uri,
           c.json_path, c.value_kind, c.label, c.target_uri, 3
    FROM canon c SEMI JOIN shared a ON a.agent = c.target_uri
    UNION ALL
    SELECT s.defect, s.obj_id, 'the Agent node', s.class, s.node_uri, s.json_path, s.value_kind, s.label, s.target_uri, 4
    FROM st s SEMI JOIN shared a ON a.agent = s.node_uri
    WHERE s.defect = 'DDBEDM-14' AND s.class = 'Agent' AND s.property = 'prefLabel'
),
titles AS (
    SELECT obj_id, min(label) AS title FROM st WHERE class = 'ProvidedCHO' AND property = 'title' GROUP BY obj_id
)
SELECT r.defect, r.obj_id, t.title, r.role, r.class AS subject_class, r.node_uri AS subject_node,
       r.json_path AS field_path, r.value_kind, r.label AS value_label, r.target_uri AS value_target
FROM rows r LEFT JOIN titles t USING (obj_id)
ORDER BY r.defect, r.ord, r.node_uri, r.json_path, r.target_uri
