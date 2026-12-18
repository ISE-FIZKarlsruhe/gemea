-- s5_disc_examples: three Media Library (sector 5) records per dc:type "Schallplatte" / "Schellackplatte" (picked
-- deterministically by hash of obj_id), one row each: title, dc:type, events (LIDO event type: participants; the
-- publisher/label sits here as an event participant, sector 5 has no ProvidedCHO publisher key), dates (TimeSpan
-- values of the record's events and dcterms:issued), identifiers (as delivered, e.g. "62755 (Bestellnummer)"),
-- format, data provider, DDB item URL. Counts in s5_disc_dctype_counts.
-- For the vinyl/shellac WEMI example of "[SLIDES] after Dryrun". Run with --root data/analysis.
WITH picks AS (
    SELECT dc_type, obj_id FROM (
        SELECT DISTINCT CASE lower(trim(label)) WHEN 'schallplatte' THEN 'Schallplatte' ELSE 'Schellackplatte' END AS dc_type,
               obj_id
        FROM statements
        WHERE sector = 5 AND class = 'ProvidedCHO' AND property = 'dcType'
          AND lower(trim(label)) IN ('schallplatte', 'schellackplatte'))
    QUALIFY row_number() OVER (PARTITION BY dc_type ORDER BY hash(obj_id)) <= 3
),
rec AS (
    SELECT s.* FROM statements s JOIN picks p USING (obj_id) WHERE s.sector = 5
),
cho AS (
    SELECT obj_id,
           string_agg(DISTINCT label, ' | ') FILTER (WHERE property = 'title') AS title,
           string_agg(DISTINCT label, ' | ') FILTER (WHERE property = 'issued') AS issued,
           string_agg(DISTINCT trim(regexp_replace(label, '\s+', ' ', 'g')), ' | ') FILTER (WHERE property = 'identifier') AS identifiers,
           string_agg(DISTINCT label, ' | ') FILTER (WHERE property = 'format') AS format,
           string_agg(DISTINCT label, ' | ') FILTER (WHERE property IN ('creator', 'contributor', 'dcPublisher')) AS cho_agents
    FROM rec WHERE class = 'ProvidedCHO' GROUP BY obj_id
),
ev_type AS (
    SELECT obj_id, node_uri, regexp_extract(any_value(target_uri), '[^/]+$') AS event_type
    FROM rec WHERE class = 'Event' AND property = 'hasType' GROUP BY ALL
),
ev AS (
    SELECT e.obj_id,
           string_agg(DISTINCT coalesce(t.event_type, '?') || ': ' || e.label, ' | ') AS events
    FROM rec e LEFT JOIN ev_type t USING (obj_id, node_uri)
    WHERE e.class = 'Event' AND e.property = 'P11_had_participant'
    GROUP BY e.obj_id
),
dates AS (
    SELECT obj_id, string_agg(DISTINCT property || '=' || label, ' | ') AS timespans
    FROM rec WHERE class = 'TimeSpan' AND label IS NOT NULL GROUP BY obj_id
),
prov AS (
    SELECT obj_id, string_agg(DISTINCT label, ' | ') AS data_provider
    FROM rec WHERE class = 'Aggregation' AND property = 'dataProvider' AND value_kind = 'literal' GROUP BY obj_id
)
SELECT p.dc_type, p.obj_id, c.title, ev.events, c.cho_agents, d.timespans, c.issued, c.identifiers, c.format,
       pr.data_provider, 'https://www.deutsche-digitale-bibliothek.de/item/' || p.obj_id AS ddb_url
FROM picks p
LEFT JOIN cho c USING (obj_id) LEFT JOIN ev USING (obj_id) LEFT JOIN dates d USING (obj_id) LEFT JOIN prov pr USING (obj_id)
ORDER BY p.dc_type, hash(p.obj_id);
