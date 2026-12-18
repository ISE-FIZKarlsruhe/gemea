-- lido_alias_event_types: LIDO event types given as an alias URI (eventType/<word>, vocnet aliasFor) vs. the
-- concept URI (lidoNNNNN), per sector x mapping version x concept: records and events per URI form.
-- Shows whether one concept carries two identifiers in the aggregated data, and whether the form follows the
-- sector or the DDB mapping version (objects.mapping_version).
-- Labels and aliases: data/reference/lido-event-types.csv (queries/sql/events/lido_event_types_reference.sql);
-- run from the gemea folder. Only event types that are a LIDO concept or one of its aliases are counted.
WITH lido AS (
    SELECT uri, notation, label_en, label_de, aliases
    FROM read_csv('data/reference/lido-event-types.csv', header = true)
),
uri_map AS (
    SELECT uri AS type_uri, uri, 'concept' AS uri_form FROM lido
    UNION ALL
    SELECT trim(a) AS type_uri, uri, 'alias' AS uri_form
    FROM (SELECT uri, unnest(string_split(aliases, ' | ')) AS a FROM lido WHERE aliases IS NOT NULL)
),
ev AS (
    -- one hasType row per event in the full layer (31,199,010 rows = events), so no grouping by node
    SELECT s.sector, s.obj_id, s.target_uri AS type_uri
    FROM statements s SEMI JOIN uri_map m ON m.type_uri = s.target_uri
    WHERE s.class = 'Event' AND s.property = 'hasType'
)
SELECT ev.sector, o.mapping_version, lido.notation, lido.label_en, lido.label_de, m.uri_form,
       count(DISTINCT ev.obj_id) AS records,
       count(*) AS events
FROM ev
JOIN uri_map m ON m.type_uri = ev.type_uri
JOIN lido ON lido.uri = m.uri
JOIN (SELECT sector, obj_id, mapping_version FROM objects) o ON o.sector = ev.sector AND o.obj_id = ev.obj_id
GROUP BY ALL
ORDER BY ev.sector, o.mapping_version, lido.notation, m.uri_form
