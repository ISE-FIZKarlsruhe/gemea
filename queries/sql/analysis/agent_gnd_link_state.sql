-- agent_gnd_link_state: how DDB agent values are linked, per sector, agent path and (event path) role:
-- GND URI, another URI, internal id only, or literal only. All 7 sectors plus all sectors (sector 0).
-- Agent paths: ProvidedCHO creator, contributor, dcPublisher (the key is dcPublisher; entity_encoding.sql misses it),
-- and hasMet -> Event.P11_had_participant, role = the event's hasType (LIDO term; eventType/* aliases resolved
-- through data/reference/lido-event-types.csv). One value = one statement row.
-- link_state: gnd_uri = target URI contains d-nb.info/gnd/ (node_ext or ext_uri, also when the target node is a
-- Concept); other_uri = any other URI target; internal_id = node_int or dangling_id (agent node or id without URI;
-- Agent nodes carry no sameAs in the Parquet, so no GND can hide behind it); literal = text only.
-- Run from the gemea folder with --root data/analysis.
WITH alias AS (
    SELECT trim(a) AS alias_uri, uri AS concept_uri
    FROM (SELECT uri, unnest(string_split(aliases, ' | ')) AS a
          FROM read_csv('data/reference/lido-event-types.csv', header = true) WHERE aliases IS NOT NULL)
),
lido AS (SELECT uri, label_en FROM read_csv('data/reference/lido-event-types.csv', header = true)),
event_role AS (
    SELECT s.sector, s.obj_id, s.node_uri,
           min(coalesce(l.label_en, l2.label_en, regexp_extract(s.target_uri, '[^/]+$'))) AS role
    FROM statements s
    LEFT JOIN lido l ON l.uri = s.target_uri
    LEFT JOIN alias a ON a.alias_uri = s.target_uri
    LEFT JOIN lido l2 ON l2.uri = a.concept_uri
    WHERE s.class = 'Event' AND s.property = 'hasType'
    GROUP BY ALL
),
vals AS (
    SELECT sector::INTEGER AS sector, obj_id, property AS path, NULL::VARCHAR AS role, value_kind, target_uri
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('creator', 'contributor', 'dcPublisher')
    UNION ALL
    SELECT s.sector::INTEGER, s.obj_id, 'event P11_had_participant', coalesce(r.role, '(no type)'), s.value_kind, s.target_uri
    FROM statements s
    LEFT JOIN event_role r ON r.sector = s.sector AND r.obj_id = s.obj_id AND r.node_uri = s.node_uri
    WHERE s.class = 'Event' AND s.property = 'P11_had_participant'
),
classified AS (
    SELECT sector, obj_id, path, role,
           CASE WHEN value_kind IN ('node_ext', 'ext_uri') AND target_uri LIKE '%d-nb.info/gnd/%' THEN 'gnd_uri'
                WHEN value_kind IN ('node_ext', 'ext_uri') THEN 'other_uri'
                WHEN value_kind IN ('node_int', 'dangling_id') THEN 'internal_id'
                ELSE 'literal' END AS link_state
    FROM vals
),
per AS (
    SELECT sector, path, role, link_state, count(*) AS n_values, count(DISTINCT obj_id) AS n_records
    FROM classified GROUP BY ALL
    UNION ALL
    SELECT 0, path, role, link_state, count(*), count(DISTINCT obj_id)
    FROM classified GROUP BY ALL
)
SELECT p.sector, coalesce(l.sector_label, 'All sectors') AS sector_label, p.path, p.role, p.link_state,
       p.n_values, p.n_records,
       round(100.0 * p.n_values / sum(p.n_values) OVER (PARTITION BY p.sector, p.path, p.role), 2) AS pct_of_path_values
FROM per p LEFT JOIN sector_labels l USING (sector)
ORDER BY p.sector, p.path, p.role NULLS FIRST, p.link_state;
