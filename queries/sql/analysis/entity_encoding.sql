-- entity_encoding: how agents, places, events, concepts, timespans reach a CHO.
-- via = direct: a ProvidedCHO property; via = event: an Event property (Event reached by CHO hasMet).
-- For node_int / node_ext targets, target_ns is the namespace of the referenced node's `about`.
-- event_type is the Event's hasType (LIDO event type URI); NULL for direct paths.
-- Direct and event rows are selected separately and unioned, so the event-type lookup is a plain
-- equi-join on Event rows only (a conditional LEFT JOIN over all statements does not scale).
WITH entity_props AS (
    -- dcPublisher is the cortex key of dc:publisher; publisher is kept in case DDB renames it (gemea #21)
    SELECT unnest(['creator', 'contributor', 'dcPublisher', 'publisher', 'spatial', 'currentLocation', 'dcSubject',
                   'dcTermSubject', 'dcTermsSubject', 'P11_had_participant', 'happenedAt', 'occuredAt']) AS property
),
direct AS (
    SELECT sector, obj_id, property, value_kind, target_class, target_ns, uri_base,
           'direct' AS via, NULL AS event_type
    FROM statements
    WHERE class = 'ProvidedCHO'
      AND (target_class IN ('Agent', 'Place', 'Event', 'Concept', 'TimeSpan')
           OR property IN (SELECT property FROM entity_props))
),
event_types AS (
    SELECT obj_id, node_uri, any_value(coalesce(target_uri, label)) AS event_type
    FROM statements
    WHERE class = 'Event' AND property = 'hasType'
    GROUP BY ALL
),
event AS (
    SELECT s.sector, s.obj_id, s.property, s.value_kind, s.target_class, s.target_ns, s.uri_base,
           'event' AS via, e.event_type
    FROM statements s
    LEFT JOIN event_types e ON e.obj_id = s.obj_id AND e.node_uri = s.node_uri
    WHERE s.class = 'Event'
      AND (s.target_class IN ('Agent', 'Place', 'Event', 'Concept', 'TimeSpan')
           OR s.property IN (SELECT property FROM entity_props))
)
SELECT sector, via, property, event_type, value_kind, target_class,
       coalesce(target_ns, uri_base) AS namespace,
       count(*) AS n_values,
       count(DISTINCT obj_id) AS n_objects
FROM (SELECT * FROM direct UNION ALL SELECT * FROM event)
GROUP BY ALL
ORDER BY sector, via, property, n_values DESC
