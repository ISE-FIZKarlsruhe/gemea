-- hasmet_events: do dangling CHO hasMet values and unlinked Events occur in the same records?
-- dangling = record has a hasMet value with no node in the record (value_kind dangling_id or ext_uri);
-- unlinked = record has an Event node that no hasMet of the record points to (issue #13).
-- token_names_event = the dangling value has the form event/<word>; same_word_event = the record also
-- has an unlinked Event whose hasType URI ends in /<word>, i.e. the likely intended target.
-- Event nodes without any property other than about leave no statements and are not counted.
WITH met AS (
    SELECT sector, obj_id, target_uri, value_kind FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'hasMet' AND target_uri IS NOT NULL
),
events AS (
    SELECT sector, obj_id, node_uri,
           any_value(regexp_extract(target_uri, '([^/]+)$', 1)) FILTER (WHERE property = 'hasType') AS type_word
    FROM statements WHERE class = 'Event' AND node_uri IS NOT NULL
    GROUP BY ALL
),
unlinked AS (
    SELECT e.* FROM events e ANTI JOIN met m ON m.obj_id = e.obj_id AND m.target_uri = e.node_uri
),
dangling AS (
    SELECT *, regexp_extract(target_uri, '^event/([^/]+)', 1) AS word FROM met
    WHERE value_kind IN ('dangling_id', 'ext_uri')
),
d AS (
    SELECT d.sector, d.obj_id, count(DISTINCT d.target_uri) AS n_dangling,
           bool_or(d.word <> '') AS token_names_event,
           bool_or(u.node_uri IS NOT NULL) AS same_word_event
    FROM dangling d
    LEFT JOIN unlinked u ON u.obj_id = d.obj_id AND d.word <> '' AND u.type_word = d.word
    GROUP BY ALL
),
u AS (SELECT sector, obj_id, count(*) AS n_unlinked FROM unlinked GROUP BY ALL),
ev AS (SELECT obj_id, count(*) AS n_events FROM events GROUP BY ALL)
SELECT o.sector, o.mapping_version,
       d.obj_id IS NOT NULL AS has_dangling_hasmet,
       u.obj_id IS NOT NULL AS has_unlinked_event,
       ev.obj_id IS NOT NULL AS has_event_node,
       coalesce(d.token_names_event, false) AS token_names_event,
       coalesce(d.same_word_event, false) AS same_word_event,
       count(*) AS n_objects,
       sum(coalesce(d.n_dangling, 0)) AS n_dangling_values,
       sum(coalesce(u.n_unlinked, 0)) AS n_unlinked_events,
       any_value(o.obj_id) AS example
FROM objects o
LEFT JOIN d ON d.obj_id = o.obj_id
LEFT JOIN u ON u.obj_id = o.obj_id
LEFT JOIN ev ON ev.obj_id = o.obj_id
GROUP BY ALL
ORDER BY o.sector, n_objects DESC
