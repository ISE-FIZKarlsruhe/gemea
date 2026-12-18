-- bare_gnd_agent_event_match: variant of literal_agent_event_match.sql for creator / contributor / dcPublisher values
-- whose resource is the bare GND prefix (http(s)://d-nb.info/gnd/ with no ID, CORTEX-07), which cls-D52 decision 27
-- (2026-12-12) rules is never an agent IRI. Can the transform take the agent from the event path instead?
--. Run with --root data/analysis.
-- Differences from literal_agent_event_match: values are value_kind ext_uri (or node) with target_uri matching
-- ^https?://d-nb\.info/gnd/?$ and a label (the name); candidates are the Agent nodes of ANY node IRI that are a
-- P11_had_participant of an Event the record's hasMet points to (example: 4PWICIFSFUMFNXTEVYU7PUDS65LIRXZQ, internal
-- Agent EC4ZAMKO2AY7VXUDOAHWX6UT4ONZ3EAT "Kiele, Irene" vs creator "Kiele, Irene (Herstellung) (Künstler/in)").
-- Match levels (each counted on its own):
--   exact          trimmed strings equal (case-sensitive);
--   comma_order    as in literal_agent_event_match (lower case, whitespace collapsed, "Last, First" -> "First Last");
--                  brackets kept, so a role in brackets blocks it;
--   comma_order_nb comma_order after dropping "(...)" and "[...]" parts on both sides (roles do not block);
--   token_set      as in literal_agent_event_match (bracket parts dropped, accents stripped, ß = ss, sorted tokens).
-- Unit: distinct (record, property, value). Rows: one per sector x provider (provider-name), plus a sector row
-- (provider NULL) and an all row. event_types_matched = LIDO hasType labels of the events whose participant matched
-- at comma_order_nb or token_set, with value counts. examples = up to 3 (obj_id: value -> matched prefLabel / '-').
WITH
bare AS (
    SELECT DISTINCT sector::VARCHAR AS sector, obj_id, property, trim(label) AS val
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('creator', 'contributor', 'dcPublisher')
      AND regexp_matches(target_uri, '^https?://d-nb\.info/gnd/?$') AND nullif(trim(label), '') IS NOT NULL
),
bare_objs AS (SELECT DISTINCT obj_id FROM bare),
part AS (
    SELECT DISTINCT m.obj_id, e.node_uri AS event_uri, p.target_uri AS agent_uri
    FROM statements m
    JOIN bare_objs USING (obj_id)
    JOIN statements p ON p.obj_id = m.obj_id AND p.class = 'Event' AND p.node_uri = m.target_uri
                         AND p.property = 'P11_had_participant'
    JOIN (SELECT DISTINCT obj_id, node_uri FROM statements WHERE class = 'Event') e
         ON e.obj_id = m.obj_id AND e.node_uri = m.target_uri
    WHERE m.class = 'ProvidedCHO' AND m.property = 'hasMet'
),
lido AS (
    -- concept URIs and their alias URIs (eventType/<word>, column aliases, ' | '-separated), both mapped to label_en
    SELECT uri, label_en FROM read_csv_auto('data/reference/lido-event-types.csv')
    UNION ALL
    SELECT trim(unnest(string_split(aliases, '|'))), label_en
    FROM read_csv_auto('data/reference/lido-event-types.csv') WHERE aliases IS NOT NULL
),
etype AS (
    -- the type is in target_uri (label is NULL for LIDO type URIs); label = LIDO label_en, else the label or URI
    SELECT s.obj_id, s.node_uri AS event_uri,
           min(coalesce(l.label_en, nullif(trim(s.label), ''), s.target_uri)) AS event_type
    FROM statements s JOIN bare_objs USING (obj_id)
    LEFT JOIN lido l ON l.uri = replace(s.target_uri, 'https://', 'http://')
    WHERE s.class = 'Event' AND s.property = 'hasType'
    GROUP BY s.obj_id, s.node_uri
),
plabel AS (
    SELECT s.obj_id, s.node_uri AS agent_uri, trim(s.label) AS plabel
    FROM statements s JOIN bare_objs USING (obj_id)
    WHERE s.class = 'Agent' AND s.property = 'prefLabel' AND s.label IS NOT NULL
),
cand AS (
    SELECT p.obj_id, p.event_uri, t.event_type, l.plabel
    FROM part p JOIN plabel l USING (obj_id, agent_uri) LEFT JOIN etype t USING (obj_id, event_uri)
),
keys AS (
    -- one key builder for both sides: s = original string
    SELECT s,
           CASE WHEN strpos(l, ',') > 0 THEN trim(substr(l, strpos(l, ',') + 1)) || ' ' || trim(substr(l, 1, strpos(l, ',') - 1)) ELSE l END AS k_comma,
           CASE WHEN strpos(nb, ',') > 0 THEN trim(substr(nb, strpos(nb, ',') + 1)) || ' ' || trim(substr(nb, 1, strpos(nb, ',') - 1)) ELSE nb END AS k_comma_nb,
           array_to_string(list_sort(list_distinct(list_filter(string_split(
               regexp_replace(regexp_replace(replace(strip_accents(lower(s)), 'ß', 'ss'),
                              '\([^)]*\)|\[[^\]]*\]', ' ', 'g'), '[^\p{L}\p{N}]+', ' ', 'g'), ' '), x -> x <> ''))), ' ') AS k_tok
    FROM (SELECT s, regexp_replace(lower(s), '\s+', ' ', 'g') AS l,
                 trim(regexp_replace(regexp_replace(lower(s), '\([^)]*\)|\[[^\]]*\]', ' ', 'g'), '\s+', ' ', 'g')) AS nb
          FROM (SELECT DISTINCT val AS s FROM bare UNION SELECT DISTINCT plabel FROM cand))
),
pairs AS (
    SELECT b.sector, b.obj_id, b.property, b.val, c.plabel, c.event_type,
           b.val = c.plabel AS m_exact,
           kb.k_comma = kc.k_comma AS m_comma,
           kb.k_comma_nb = kc.k_comma_nb AND kb.k_comma_nb <> '' AS m_comma_nb,
           kb.k_tok = kc.k_tok AND kb.k_tok <> '' AS m_tok
    FROM bare b
    JOIN cand c USING (obj_id)
    JOIN keys kb ON kb.s = b.val
    JOIN keys kc ON kc.s = c.plabel
),
per_value AS (
    SELECT b.sector, b.obj_id, b.property, b.val, o.provider_id,
           bool_or(p.obj_id IS NOT NULL) AS has_participant,
           coalesce(bool_or(p.m_exact), false) AS m_exact,
           coalesce(bool_or(p.m_comma), false) AS m_comma,
           coalesce(bool_or(p.m_comma_nb), false) AS m_comma_nb,
           coalesce(bool_or(p.m_tok), false) AS m_tok,
           min(p.plabel) FILTER (WHERE p.m_comma_nb OR p.m_tok) AS matched_plabel,
           min(p.event_type) FILTER (WHERE p.m_comma_nb OR p.m_tok) AS matched_event_type
    FROM bare b JOIN (SELECT obj_id, provider_id FROM objects) o USING (obj_id) LEFT JOIN pairs p USING (sector, obj_id, property, val)
    GROUP BY b.sector, b.obj_id, b.property, b.val, o.provider_id
),
pname AS (
    SELECT provider_id, min(value) AS provider_name FROM providers
    WHERE json_path = 'provider-info.provider-name' GROUP BY provider_id
),
grid AS (
    SELECT sector, provider_id, GROUPING(sector, provider_id) AS g,
           count(*) AS n_values, count(DISTINCT obj_id) AS n_records,
           count(*) FILTER (WHERE has_participant) AS n_values_with_event_participant,
           count(*) FILTER (WHERE m_exact) AS n_match_exact,
           count(*) FILTER (WHERE m_comma) AS n_match_comma_order,
           count(*) FILTER (WHERE m_comma_nb) AS n_match_comma_order_nb,
           count(*) FILTER (WHERE m_tok) AS n_match_token_set,
           count(*) FILTER (WHERE NOT (m_comma_nb OR m_tok)) AS n_unmatched_stay_literal,
           list(obj_id || ': ' || val || ' -> ' || coalesce(matched_plabel, '-') ORDER BY hash(obj_id || val))[1:3] AS ex
    FROM per_value GROUP BY GROUPING SETS ((), (sector), (sector, provider_id))
),
types AS (
    SELECT sector, provider_id, g,
           string_agg(event_type || ' ' || n, '; ' ORDER BY n DESC) AS event_types_matched
    FROM (SELECT sector, provider_id, GROUPING(sector, provider_id) AS g,
                 coalesce(matched_event_type, '(no type)') AS event_type, count(*) AS n
          FROM per_value WHERE m_comma_nb OR m_tok
          GROUP BY GROUPING SETS ((matched_event_type), (sector, matched_event_type), (sector, provider_id, matched_event_type)))
    GROUP BY sector, provider_id, g
)
SELECT CASE gr.g WHEN 3 THEN 'all' WHEN 1 THEN 'sector' ELSE 'provider' END AS level,
       gr.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = gr.sector), 'All') AS sector_label,
       gr.provider_id, pn.provider_name,
       n_values, n_records, n_values_with_event_participant,
       n_match_exact, n_match_comma_order, n_match_comma_order_nb, n_match_token_set,
       round(100.0 * n_match_comma_order_nb / n_values, 2) AS pct_comma_order_nb,
       round(100.0 * n_match_token_set / n_values, 2) AS pct_token_set,
       n_unmatched_stay_literal, t.event_types_matched, array_to_string(ex, ' | ') AS examples
FROM grid gr
LEFT JOIN types t ON t.g = gr.g AND t.sector IS NOT DISTINCT FROM gr.sector AND t.provider_id IS NOT DISTINCT FROM gr.provider_id
LEFT JOIN pname pn ON pn.provider_id = gr.provider_id
ORDER BY gr.g DESC, gr.sector::BIGINT, n_values DESC;
