-- agent_encoding: how agent values (dc:creator, dc:contributor, dc:publisher) reach a CHO, literal vs URI.
-- via = direct: ProvidedCHO creator / contributor / dcPublisher (the cortex key for dc:publisher is dcPublisher, not publisher).
-- via = event: Event P11_had_participant, for every Event node in the record.
-- event_reached: true if a CHO hasMet of the same record points to the Event (node_uri), false for unlinked
-- Events (DDB-platform `DDBEDM-10` in ddb_issue_counts, GeMeA issue #13); NULL for direct values.
-- value_kind as in statements: literal, ext_uri, node_ext, node_int, dangling_id.
-- event_type is the Event's hasType (LIDO event type URI or label); NULL for direct values.
-- namespace = target_ns, else uri_base; for node_int it is NULL (internal hash id).
WITH direct AS (
    SELECT sector, obj_id, property, value_kind, target_class, target_ns, uri_base,
           'direct' AS via, NULL AS event_type, NULL::BOOLEAN AS event_reached
    FROM statements
    WHERE class = 'ProvidedCHO'
      AND property IN ('creator', 'contributor', 'dcPublisher')
),
reached AS (
    SELECT DISTINCT obj_id, target_uri AS node_uri
    FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'hasMet' AND target_uri IS NOT NULL
),
event_types AS (
    SELECT obj_id, node_uri, any_value(coalesce(target_uri, label)) AS event_type
    FROM statements
    WHERE class = 'Event' AND property = 'hasType'
    GROUP BY ALL
),
event AS (
    SELECT s.sector, s.obj_id, s.property, s.value_kind, s.target_class, s.target_ns, s.uri_base,
           'event' AS via, e.event_type, (r.node_uri IS NOT NULL) AS event_reached
    FROM statements s
    LEFT JOIN event_types e ON e.obj_id = s.obj_id AND e.node_uri = s.node_uri
    LEFT JOIN reached r ON r.obj_id = s.obj_id AND r.node_uri = s.node_uri
    WHERE s.class = 'Event' AND s.property = 'P11_had_participant'
)
SELECT sector, via, event_reached, property, event_type, value_kind, target_class,
       coalesce(target_ns, uri_base) AS namespace,
       count(*) AS n_values,
       count(DISTINCT obj_id) AS n_objects
FROM (SELECT * FROM direct UNION ALL SELECT * FROM event)
GROUP BY ALL
ORDER BY sector, via, event_reached DESC, property, event_type, n_values DESC
