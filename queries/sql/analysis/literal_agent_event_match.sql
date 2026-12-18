-- literal_agent_event_match: proposed "Linking Using Events" method.
-- A ProvidedCHO creator / contributor / dcPublisher value that is a literal only (value_kind literal, no URI) is
-- matched against the prefLabels of the record's edm:Agent nodes whose node IRI is a GND IRI (d-nb.info/gnd/…).
-- Event participants carry no name of their own: Event.P11_had_participant holds only the Agent IRI, and the name is
-- the prefLabel of the Agent node with that IRI in the same record. Subset "event": the matched GND Agent is also a
-- P11_had_participant of an Event that the record's hasMet points to (the method of the slide).
-- Match levels, each counted on its own (exact ⊆ comma_order ⊆ token_set):
--   exact        trimmed strings equal (case-sensitive);
--   comma_order  lower-cased, whitespace collapsed, "Last, First" turned into "First Last" on both sides
--                (split at the first comma), then equal;
--   token_set    equal token sets with the tokens of ddbedm15_agent_duplicates.sql (bracket parts dropped,
--                accents stripped, ß = ss), so life dates or roles in brackets do not block a match; context only.
-- Unit: distinct (record, property, literal) values. Base: all literal values; those in records with at least one
-- GND Agent node. One row per sector x property, with sector 0 = all sectors and property 'all'.
-- Run with --root data/analysis or data/analysis_goethe_faust.
WITH
lit AS (
    SELECT DISTINCT sector::INTEGER AS sector, obj_id, property, trim(label) AS literal
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('creator', 'contributor', 'dcPublisher')
      AND value_kind = 'literal' AND label IS NOT NULL AND trim(label) <> ''
),
lit_objs AS (SELECT DISTINCT obj_id FROM lit),
gnd_agents AS (
    SELECT DISTINCT a.obj_id, a.node_uri AS agent_uri, trim(a.label) AS plabel
    FROM statements a JOIN lit_objs USING (obj_id)
    WHERE a.class = 'Agent' AND a.property = 'prefLabel' AND a.label IS NOT NULL
      AND regexp_matches(a.node_uri, '^https?://d-nb\.info/gnd/')
),
participants AS (
    SELECT DISTINCT m.obj_id, p.target_uri AS agent_uri
    FROM statements m
    JOIN lit_objs USING (obj_id)
    JOIN statements p ON p.obj_id = m.obj_id AND p.class = 'Event' AND p.node_uri = m.target_uri
                         AND p.property = 'P11_had_participant'
    WHERE m.class = 'ProvidedCHO' AND m.property = 'hasMet'
),
agents_norm AS (
    SELECT g.obj_id, g.agent_uri, g.plabel, p.agent_uri IS NOT NULL AS is_participant,
           CASE WHEN strpos(l, ',') > 0
                THEN trim(substr(l, strpos(l, ',') + 1)) || ' ' || trim(substr(l, 1, strpos(l, ',') - 1))
                ELSE l END AS k_comma,
           array_to_string(list_sort(list_distinct(list_filter(string_split(
               regexp_replace(regexp_replace(replace(strip_accents(lower(g.plabel)), 'ß', 'ss'),
                              '\([^)]*\)|\[[^\]]*\]', ' ', 'g'), '[^\p{L}\p{N}]+', ' ', 'g'), ' '), x -> x <> ''))), ' ') AS k_tok
    FROM (SELECT *, regexp_replace(lower(plabel), '\s+', ' ', 'g') AS l FROM gnd_agents) g
    LEFT JOIN participants p USING (obj_id, agent_uri)
),
gnd_objs AS (SELECT DISTINCT obj_id FROM gnd_agents),
lit_norm AS (
    SELECT sector, obj_id, property, literal,
           CASE WHEN strpos(l, ',') > 0
                THEN trim(substr(l, strpos(l, ',') + 1)) || ' ' || trim(substr(l, 1, strpos(l, ',') - 1))
                ELSE l END AS k_comma,
           array_to_string(list_sort(list_distinct(list_filter(string_split(
               regexp_replace(regexp_replace(replace(strip_accents(lower(literal)), 'ß', 'ss'),
                              '\([^)]*\)|\[[^\]]*\]', ' ', 'g'), '[^\p{L}\p{N}]+', ' ', 'g'), ' '), x -> x <> ''))), ' ') AS k_tok
    FROM (SELECT *, regexp_replace(lower(literal), '\s+', ' ', 'g') AS l FROM lit JOIN gnd_objs USING (obj_id))
),
matched AS (
    SELECT l.sector, l.obj_id, l.property, l.literal,
           bool_or(l.literal = a.plabel) AS m_exact,
           bool_or(l.k_comma = a.k_comma) AS m_comma,
           bool_or(l.k_tok = a.k_tok AND l.k_tok <> '') AS m_tok,
           bool_or(l.literal = a.plabel AND a.is_participant) AS e_exact,
           bool_or(l.k_comma = a.k_comma AND a.is_participant) AS e_comma,
           bool_or(l.k_tok = a.k_tok AND l.k_tok <> '' AND a.is_participant) AS e_tok
    FROM lit_norm l JOIN agents_norm a ON a.obj_id = l.obj_id
    GROUP BY ALL
),
per_value AS (
    SELECT l.sector, l.obj_id, l.property, l.literal, g.obj_id IS NOT NULL AS in_gnd_rec,
           coalesce(m_exact, false) AS m_exact, coalesce(m_comma, false) AS m_comma, coalesce(m_tok, false) AS m_tok,
           coalesce(e_exact, false) AS e_exact, coalesce(e_comma, false) AS e_comma, coalesce(e_tok, false) AS e_tok
    FROM lit l
    LEFT JOIN gnd_objs g USING (obj_id)
    LEFT JOIN matched m USING (sector, obj_id, property, literal)
),
grid AS (
    SELECT coalesce(sector, 0) AS sector, coalesce(property, 'all') AS property,
           count(*) AS n_literal_values,
           count(DISTINCT obj_id) AS n_literal_records,
           count(*) FILTER (WHERE in_gnd_rec) AS n_values_in_gnd_agent_records,
           count(*) FILTER (WHERE m_exact) AS n_match_exact,
           count(*) FILTER (WHERE m_comma) AS n_match_comma_order,
           count(*) FILTER (WHERE m_tok) AS n_match_token_set,
           count(*) FILTER (WHERE e_exact) AS n_event_exact,
           count(*) FILTER (WHERE e_comma) AS n_event_comma_order,
           count(*) FILTER (WHERE e_tok) AS n_event_token_set,
           count(DISTINCT obj_id) FILTER (WHERE e_comma) AS n_records_event_comma_order
    FROM per_value
    GROUP BY GROUPING SETS ((sector, property), (sector), (property), ())
)
SELECT g.sector, coalesce(sl.sector_label, 'All sectors') AS sector_label, g.property,
       n_literal_values, n_literal_records, n_values_in_gnd_agent_records,
       n_match_exact, n_match_comma_order, n_match_token_set,
       n_event_exact, n_event_comma_order, n_event_token_set, n_records_event_comma_order,
       round(100.0 * n_match_comma_order / nullif(n_literal_values, 0), 3) AS pct_comma_of_literals,
       round(100.0 * n_event_comma_order / nullif(n_literal_values, 0), 3) AS pct_event_comma_of_literals
FROM grid g LEFT JOIN sector_labels sl ON sl.sector = g.sector
ORDER BY g.sector, g.property = 'all' DESC, g.property
