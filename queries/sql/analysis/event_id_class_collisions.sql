-- Bare IDs that are the about of an Event and of a node of another class in the same record, per sector and
-- other class. build_bare_id_index maps an ID to one IRI (last class in JSON order wins), so once Event IDs
-- are record-scoped (cls-D53 amendment) such an ID would link to only one of the two nodes.
-- Question (sprint-01 draft 08, gemea #12): does the collision occur, and how often?
WITH ev AS (
    SELECT DISTINCT sector, obj_id, node_uri FROM statements WHERE class = 'Event'
),
other AS (
    SELECT DISTINCT obj_id, node_uri, class FROM statements WHERE class <> 'Event'
)
SELECT
    ev.sector,
    other.class AS other_class,
    count(*) AS collisions,
    count(DISTINCT ev.obj_id) AS records,
    min(ev.obj_id) AS example_obj_id,
    min(ev.node_uri) AS example_id
FROM ev
JOIN other ON other.obj_id = ev.obj_id AND other.node_uri = ev.node_uri
GROUP BY ALL
ORDER BY ev.sector, other_class;
