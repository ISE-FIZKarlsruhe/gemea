-- agent_role_strings: which agent roles the DDB records state, per sector and path, as input for a
-- role string -> RDA agent property table (mocho freeze items WEMI / RDA and edm:Agent, 2026-11-28).
-- Shortcut path: ProvidedCHO creator / contributor (literal, or the prefLabel of the Agent node it points
-- to); each parenthesised part of the name is one value, e.g. "Pisarek, Abraham (Fotografische Aufnahme)
-- (Fotograf)" -> "Fotografische Aufnahme", "Fotograf".
--   source paren_date: the part looks like a date (digits, blanks, "-", "–", ".", "/", "?", "ca")
--   source paren_text: every other part (roles, activities, other qualifiers; sorted by hand later)
-- Event path: hasMet -> Event -> P11_had_participant -> Agent; the role is the Event's hasType.
--   source event_type: hasType URI of an Event that has at least one P11_had_participant
-- Comparison: source pair = a paren_text value and an event_type in the same record (records on both
-- paths), value "<paren_text> <=> <event_type>".
-- Top 50 values per sector, path and source by records; n_values = occurrences, n_records = records.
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
paren_parts AS (
    SELECT sector, obj_id, trim(p) AS part
    FROM (SELECT sector, obj_id, unnest(regexp_extract_all(nm, '\(([^()]*)\)', 1)) AS p
          FROM shortcut_names WHERE nm LIKE '%(%)%')
    WHERE trim(p) <> ''
),
shortcut_vals AS (
    SELECT sector, obj_id, 'shortcut' AS path,
           CASE WHEN regexp_matches(lower(part), '^(ca\.?\s*)?[0-9][0-9 ?./\-–]*$') THEN 'paren_date'
                ELSE 'paren_text' END AS source,
           part AS value
    FROM paren_parts
),
participant_events AS (
    SELECT DISTINCT sector, obj_id, node_uri
    FROM statements WHERE class = 'Event' AND property = 'P11_had_participant'
),
event_vals AS (
    SELECT s.sector, s.obj_id, 'event' AS path, 'event_type' AS source, s.target_uri AS value
    FROM statements s
    JOIN participant_events e ON e.obj_id = s.obj_id AND e.node_uri = s.node_uri
    WHERE s.class = 'Event' AND s.property = 'hasType' AND s.target_uri IS NOT NULL
),
pair_vals AS (
    SELECT DISTINCT t.sector, t.obj_id, 'both' AS path, 'pair' AS source,
           t.value || ' <=> ' || e.value AS value
    FROM (SELECT DISTINCT sector, obj_id, value FROM shortcut_vals WHERE source = 'paren_text') t
    JOIN (SELECT DISTINCT obj_id, value FROM event_vals) e USING (obj_id)
),
all_vals AS (
    SELECT * FROM shortcut_vals
    UNION ALL SELECT * FROM event_vals
    UNION ALL SELECT * FROM pair_vals
),
counted AS (
    SELECT sector, path, source, value,
           count(*) AS n_values, count(DISTINCT obj_id) AS n_records
    FROM all_vals GROUP BY ALL
)
SELECT * FROM counted
QUALIFY row_number() OVER (PARTITION BY sector, path, source ORDER BY n_records DESC, value) <= 50
ORDER BY sector, path, source, n_records DESC, value
