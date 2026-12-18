-- agent_role_by_string: for each parenthesised role string of an agent name on the shortcut path
-- (ProvidedCHO creator / contributor), the records per sector and the LIDO event types in which the SAME
-- agent takes part on the event path (hasMet -> Event -> P11_had_participant), for the role -> RDA options
-- table of mocho freeze item edm:Agent (agent-role-matrix, 2026-11-28).
-- Strings covered: every non-date part that is among the top 50 of any sector in agent_role_strings.sql,
-- counted here over the whole Parquet, so the per-sector counts are complete for those strings.
-- Same agent: the shortcut name and the participant's prefLabel share a name key (parenthesised parts
-- dropped, lower-case letter/digit tokens, sorted), within one record. Not GND identity.
-- same_agent_event_types: up to 5 event types with the records in which the pairing occurs.
WITH agent_names AS (
    SELECT obj_id, node_uri, min(label) AS label
    FROM statements WHERE class = 'Agent' AND property = 'prefLabel' AND label IS NOT NULL
    GROUP BY ALL
),
shortcut_names AS (
    SELECT s.sector, s.obj_id, coalesce(a.label, s.label) AS nm
    FROM statements s LEFT JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')
),
parts AS (
    SELECT sector, obj_id, nm, trim(p) AS part
    FROM (SELECT sector, obj_id, nm, unnest(regexp_extract_all(nm, '\(([^()]*)\)', 1)) AS p
          FROM shortcut_names WHERE nm LIKE '%(%)%')
    WHERE trim(p) <> ''
      AND NOT regexp_matches(lower(trim(p)), '^(ca\.?\s*)?[0-9][0-9 ?./\-–]*$')
),
per_sector AS (
    SELECT part, sector, count(DISTINCT obj_id) AS n_records FROM parts GROUP BY ALL
),
covered AS (
    SELECT DISTINCT part FROM per_sector
    QUALIFY row_number() OVER (PARTITION BY sector ORDER BY n_records DESC, part) <= 50
),
part_keys AS (
    SELECT p.sector, p.obj_id, p.part,
           array_to_string(list_sort(list_filter(string_split(regexp_replace(regexp_replace(
               lower(p.nm), '\([^)]*\)', ' ', 'g'), '[^\p{L}\p{N}]+', ' ', 'g'), ' '), x -> x <> '')), ' ') AS k
    FROM parts p SEMI JOIN covered c ON c.part = p.part
),
participants AS (
    SELECT s.obj_id, s.node_uri AS event_uri,
           array_to_string(list_sort(list_filter(string_split(regexp_replace(regexp_replace(
               lower(a.label), '\([^)]*\)', ' ', 'g'), '[^\p{L}\p{N}]+', ' ', 'g'), ' '), x -> x <> '')), ' ') AS k
    FROM statements s JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'Event' AND s.property = 'P11_had_participant'
),
event_types AS (
    SELECT obj_id, node_uri AS event_uri, replace(target_uri, 'http://terminology.lido-schema.org/', '') AS event_type
    FROM statements WHERE class = 'Event' AND property = 'hasType' AND target_uri IS NOT NULL
),
same_agent AS (
    SELECT pk.part, pk.sector, et.event_type, count(DISTINCT pk.obj_id) AS n
    FROM part_keys pk
    JOIN participants pa ON pa.obj_id = pk.obj_id AND pa.k = pk.k AND pk.k <> ''
    JOIN event_types et ON et.obj_id = pa.obj_id AND et.event_uri = pa.event_uri
    GROUP BY ALL
),
same_agent_top AS (
    SELECT part, sector, string_agg(event_type || ':' || n, '; ' ORDER BY n DESC) AS same_agent_event_types
    FROM (SELECT * FROM same_agent QUALIFY row_number() OVER (PARTITION BY part, sector ORDER BY n DESC) <= 5)
    GROUP BY ALL
)
SELECT ps.part AS role_string, ps.sector, ps.n_records, st.same_agent_event_types
FROM per_sector ps SEMI JOIN covered c ON c.part = ps.part
LEFT JOIN same_agent_top st USING (part, sector)
ORDER BY ps.part, ps.sector
