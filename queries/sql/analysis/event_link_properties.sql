-- Links to Event nodes inside a record: which class and property point to an Event about of the same
-- record, per sector, and the form of the Event about (32-character DDB ID, "#/..." pointer, other).
-- Question (sprint-01 draft 08, gemea #12): which values must take the record-scoped Event IRI
-- urn:ddbedm:<object-id>:<event-id> (cls-D53 amendment), so that no link keeps the old urn:ddbedm:<event-id>?
WITH ev AS (
    SELECT DISTINCT obj_id, node_uri FROM statements WHERE class = 'Event'
)
SELECT
    s.sector,
    s.class,
    s.property,
    CASE
        WHEN regexp_matches(s.target_uri, '^[A-Z2-7]{32}$') THEN 'ddb_id'
        WHEN s.target_uri LIKE '#%'                       THEN 'hash_pointer'
        ELSE 'other'
    END AS event_id_form,
    count(*) AS links,
    count(DISTINCT s.obj_id) AS records,
    min(s.obj_id) AS example_obj_id,
    min(s.target_uri) AS example_event_id
FROM statements s
JOIN ev ON ev.obj_id = s.obj_id AND ev.node_uri = s.target_uri
GROUP BY ALL
ORDER BY s.sector, s.class, s.property, event_id_form;
