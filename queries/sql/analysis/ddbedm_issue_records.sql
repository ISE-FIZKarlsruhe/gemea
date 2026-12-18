-- ddbedm_issue_records: records affected by three DDB-EDM structural issues, one per Zaveri dimension, per sector
-- and in total (sector 0), all records of the sector as denominator, with one example record (smallest obj_id)
-- and its title.
--   DDBEDM-06 hasMet event tokens (CS9)  as ddb_issue_counts.sql: CHO hasMet value of kind dangling_id or ext_uri
--                                        (no node in the record has it as about)
--   DDBEDM-10 unlinked Events (CM2)      as ddb_issue_counts.sql: Event node that no CHO hasMet points to
--   DDBEDM-14 parallel paths (CN1)       countable form chosen here (agents only; places and concepts not counted):
--     DDBEDM-14 (same node)   one Agent node is the target of a CHO creator or contributor AND of
--                             P11_had_participant of an Event that the CHO's hasMet points to
--     DDBEDM-14 (same name)   a CHO creator or contributor literal (no node) equals, trimmed and lower-cased,
--                             the label of such a P11_had_participant; the shortcut carries the name only
--     DDBEDM-14 (either)      records with either form
--   Agreement only: a record counts when both paths reach the same agent; paths that disagree are not counted.
-- Run with --root data/analysis (or data/analysis_goethe_faust).
WITH
met AS (
    SELECT sector, obj_id, target_uri, value_kind FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'hasMet' AND target_uri IS NOT NULL
),
d06 AS (
    SELECT DISTINCT 'DDBEDM-06' AS defect, sector, obj_id FROM met WHERE value_kind IN ('dangling_id', 'ext_uri')
),
events AS (
    SELECT DISTINCT sector, obj_id, node_uri FROM statements WHERE class = 'Event' AND node_uri IS NOT NULL
),
d10 AS (
    SELECT DISTINCT 'DDBEDM-10' AS defect, e.sector, e.obj_id FROM events e
    ANTI JOIN met m ON m.sector = e.sector AND m.obj_id = e.obj_id AND m.target_uri = e.node_uri
),
-- canonical path: CHO hasMet -> Event -> P11_had_participant
canon AS (
    SELECT p.sector, p.obj_id, p.target_uri AS agent, lower(trim(p.label)) AS name
    FROM statements p
    SEMI JOIN met m ON m.sector = p.sector AND m.obj_id = p.obj_id AND m.target_uri = p.node_uri
    WHERE p.class = 'Event' AND p.property = 'P11_had_participant'
),
shortcut AS (
    SELECT sector, obj_id, target_uri AS agent, value_kind, lower(trim(label)) AS name FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('creator', 'contributor')
),
d14_node AS (
    SELECT DISTINCT 'DDBEDM-14 (same node)' AS defect, s.sector, s.obj_id
    FROM shortcut s JOIN canon c ON c.sector = s.sector AND c.obj_id = s.obj_id AND c.agent = s.agent
    WHERE s.agent IS NOT NULL
),
d14_name AS (
    SELECT DISTINCT 'DDBEDM-14 (same name)' AS defect, s.sector, s.obj_id
    FROM shortcut s JOIN canon c ON c.sector = s.sector AND c.obj_id = s.obj_id AND c.name = s.name
    WHERE s.value_kind = 'literal' AND s.name <> ''
),
d14_any AS (
    SELECT DISTINCT 'DDBEDM-14 (either)' AS defect, sector, obj_id
    FROM (SELECT sector, obj_id FROM d14_node UNION ALL SELECT sector, obj_id FROM d14_name)
),
hits AS (
    SELECT * FROM d06 UNION ALL SELECT * FROM d10
    UNION ALL SELECT * FROM d14_node UNION ALL SELECT * FROM d14_name UNION ALL SELECT * FROM d14_any
),
issues AS (
    SELECT * FROM (VALUES
        ('DDBEDM-06', 'hasMet event tokens', 'CS9 domain/range'),
        ('DDBEDM-10', 'unlinked Events', 'CM2 property completeness'),
        ('DDBEDM-14 (same node)', 'parallel paths, same Agent node', 'CN1 intensional conciseness'),
        ('DDBEDM-14 (same name)', 'parallel paths, literal = participant name', 'CN1 intensional conciseness'),
        ('DDBEDM-14 (either)', 'parallel paths, either form', 'CN1 intensional conciseness')) AS t(defect, label, zaveri)
),
size AS (
    SELECT sector::INTEGER AS sector, count(*) AS n_records FROM objects GROUP BY ALL
    UNION ALL SELECT 0, count(*) FROM objects
),
counts AS (
    SELECT defect, sector::INTEGER AS sector, count(*) AS n_records_affected, min(obj_id) AS example_obj_id
    FROM hits GROUP BY ALL
    UNION ALL
    SELECT defect, 0, count(*), min(obj_id) FROM hits GROUP BY defect
),
titles AS (
    SELECT obj_id, min(label) AS title FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'title' AND obj_id IN (SELECT example_obj_id FROM counts)
    GROUP BY obj_id
)
SELECT i.defect, i.label, i.zaveri, s.sector, coalesce(l.sector_label, 'All sectors') AS sector_label,
       coalesce(c.n_records_affected, 0) AS n_records_affected, s.n_records,
       round(100.0 * coalesce(c.n_records_affected, 0) / s.n_records, 2) AS pct_records,
       c.example_obj_id, t.title AS example_title
FROM issues i
CROSS JOIN size s
LEFT JOIN counts c ON c.defect = i.defect AND c.sector = s.sector
LEFT JOIN titles t ON t.obj_id = c.example_obj_id
LEFT JOIN sector_labels l ON l.sector = s.sector
ORDER BY i.defect, s.sector
