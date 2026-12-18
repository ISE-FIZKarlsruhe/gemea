-- agent_role_dedikator_level: records with the agent role "Dedikator" (dedicator), per sector x provider dataset x
-- media type x hierarchy type x dc:type x path x event type, with the signals that tell a dedication of the work
-- (rdaw:P10048 "has dedicator agent") from a dedication written on one copy (rdai:P40014 "has inscriber"), plus a
-- title sample of 15 records;
-- dedicatee_level_* queries behind the cls-D09 amendment (2026-11-30).
-- Dedikator record: an Agent prefLabel or a ProvidedCHO creator / contributor / dcPublisher value contains
-- "dedikator" (case-insensitive). role_form: parenthesised = "(Dedikator)" ending a name; free_text = otherwise
-- (s4: "... ist auch Dedikator" inside an attribution note).
-- path (per record, all that apply, joined with "+"): shortcut = the value sits on ProvidedCHO creator /
-- contributor / dcPublisher (directly or as the prefLabel of the linked Agent); event = an Event P11_had_participant
-- links the Dedikator Agent node; wasPresentAt = the Dedikator Agent node points to an Event; subject = a ProvidedCHO
-- subject property links it; unlinked_node = the Dedikator Agent node is referenced by nothing in the record and
-- references nothing (only a prefLabel).
-- event_types: LIDO types of the Events the Dedikator takes part in (event / wasPresentAt path); for records with no
-- such Event, "record: " + all event types of the record (which Event the Dedikator belongs to is then unknown).
-- Signals (portal view display fields, as in dedicatee_level_records): has_inscription = flex_mus_neu_300
-- Beschriftung; inscription_dedication_word = that text has dedica / dedié / dédié / dicat / gewidm / zugeeign /
-- consecr / offert / d.d. / widm; copy_word = eigenh., handschriftl., Autograph, Widmungsexemplar, Provenienz,
-- Exlibris, Geschenk, Zueignung in title or any non-agent display field; print_technique = ProvidedCHO format or
-- Material/Technik / extent fields name a print technique (Radierung, Kupferstich, Holzschnitt, Stich, Lithograph,
-- Druck, Mezzotint, Aquatinta); has_dedicatee = the record also has a Widmungsempfänger agent.
-- row_kind: breakdown = one row per combination, each record once (n_records adds up to the Dedikator records);
-- sample = 15 records in fixed hash order, n_records = 1: s2 4, s4 2, s5 1 (all), s6 8 in four strata of 2 (first
-- match wins: copy word, dc:type not a print, dedication word in the inscription, rest).
-- Run from the gemea folder (reads data/reference/lido-event-types.csv).
WITH ded_nodes AS (
    SELECT sector, obj_id, node_uri, min(label) AS label FROM statements
    WHERE class = 'Agent' AND property = 'prefLabel' AND regexp_matches(label, '(?i)dedikator')
    GROUP BY ALL
),
ded_short AS (
    SELECT s.sector, s.obj_id, coalesce(n.label, s.label) AS label
    FROM statements s LEFT JOIN ded_nodes n ON n.obj_id = s.obj_id AND n.node_uri = s.target_uri
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor', 'dcPublisher')
      AND (n.node_uri IS NOT NULL OR regexp_matches(s.label, '(?i)dedikator'))
),
ded AS (
    SELECT sector, obj_id, min(label) AS dedicator_label,
           CASE WHEN bool_or(regexp_matches(label, '\(\s*Dedikator\s*\)')) THEN 'parenthesised' ELSE 'free_text' END AS role_form
    FROM (SELECT sector, obj_id, label FROM ded_nodes UNION ALL SELECT sector, obj_id, label FROM ded_short)
    GROUP BY ALL
),
-- links into and out of the Dedikator Agent nodes
node_in AS (
    SELECT s.obj_id, s.class, s.property, s.node_uri AS from_node, n.node_uri
    FROM statements s JOIN ded_nodes n ON n.obj_id = s.obj_id AND n.node_uri = s.target_uri
    WHERE s.sector IN (SELECT DISTINCT sector FROM ded_nodes)
),
node_out AS (
    SELECT s.obj_id, s.target_uri AS event_node
    FROM statements s JOIN ded_nodes n ON n.obj_id = s.obj_id AND n.node_uri = s.node_uri
    WHERE s.class = 'Agent' AND s.property = 'wasPresentAt'
),
unlinked AS (
    SELECT n.obj_id FROM ded_nodes n
    WHERE NOT EXISTS (SELECT 1 FROM node_in i WHERE i.obj_id = n.obj_id AND i.node_uri = n.node_uri)
      AND NOT EXISTS (SELECT 1 FROM statements s WHERE s.sector = n.sector AND s.obj_id = n.obj_id
                      AND s.class = 'Agent' AND s.node_uri = n.node_uri AND s.property <> 'prefLabel')
    GROUP BY n.obj_id
),
paths AS (
    SELECT obj_id, string_agg(DISTINCT p, '+' ORDER BY p) AS path FROM (
        SELECT obj_id, 'shortcut' AS p FROM ded_short
        UNION ALL SELECT obj_id, 'event' FROM node_in WHERE class = 'Event' AND property = 'P11_had_participant'
        UNION ALL SELECT obj_id, 'wasPresentAt' FROM node_out
        UNION ALL SELECT obj_id, 'subject' FROM node_in WHERE class = 'ProvidedCHO' AND property ILIKE '%subject%'
        UNION ALL SELECT obj_id, 'unlinked_node' FROM unlinked
    ) GROUP BY obj_id
),
lido AS (
    SELECT uri, notation, label_en FROM read_csv('data/reference/lido-event-types.csv', header = true)
),
ev_types AS (
    SELECT s.obj_id, s.node_uri, coalesce(l.notation || ' ' || l.label_en, s.target_uri) AS ev_type
    FROM statements s LEFT JOIN lido l ON l.uri = s.target_uri
    WHERE s.class = 'Event' AND s.property = 'hasType'
      AND s.sector IN (SELECT DISTINCT sector FROM ded) AND s.obj_id IN (SELECT obj_id FROM ded)
),
ded_events AS (
    SELECT obj_id, from_node AS event_node FROM node_in WHERE class = 'Event' AND property = 'P11_had_participant'
    UNION SELECT obj_id, event_node FROM node_out
),
event_types AS (
    SELECT d.obj_id,
           coalesce((SELECT string_agg(DISTINCT e.ev_type, ' | ' ORDER BY e.ev_type)
                     FROM ded_events x JOIN ev_types e ON e.obj_id = x.obj_id AND e.node_uri = x.event_node
                     WHERE x.obj_id = d.obj_id),
                    'record: ' || (SELECT string_agg(DISTINCT e.ev_type, ' | ' ORDER BY e.ev_type)
                                   FROM ev_types e WHERE e.obj_id = d.obj_id),
                    '(no event)') AS event_types
    FROM ded d
),
dedicatee AS (
    SELECT DISTINCT obj_id FROM statements
    WHERE sector IN (SELECT DISTINCT sector FROM ded) AND obj_id IN (SELECT obj_id FROM ded) AND label IS NOT NULL
      AND ((class = 'Agent' AND property = 'prefLabel') OR (class = 'ProvidedCHO' AND property IN ('creator', 'contributor')))
      AND regexp_matches(label, '(?i)widmungsempf')
),
cho AS (
    SELECT obj_id,
           min(label) FILTER (WHERE property = 'title') AS title,
           string_agg(DISTINCT label, ' | ' ORDER BY label) FILTER (WHERE property = 'dcType') AS dc_types,
           string_agg(DISTINCT label, ' | ' ORDER BY label) FILTER (WHERE property = 'format') AS formats
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('title', 'dcType', 'format') AND label IS NOT NULL
      AND sector IN (SELECT DISTINCT sector FROM ded) AND obj_id IN (SELECT obj_id FROM ded)
    GROUP BY obj_id
),
view AS (
    SELECT obj_id,
           string_agg(value, ' | ') FILTER (WHERE field_key = 'flex_mus_neu_300') AS inscription,
           string_agg(value, ' | ') FILTER (WHERE field_key IN ('flex_mus_neu_060', 'flex_bibl_009', 'flex_arch_012')) AS technique_extent,
           string_agg(value, ' | ') FILTER (WHERE field_key NOT IN ('flex_mus_neu_110', 'flex_bibl_002', 'flex_arch_014')) AS all_text
    FROM record_fields
    WHERE block = 'view' AND usage = 'display'
      AND sector IN (SELECT DISTINCT sector FROM ded) AND obj_id IN (SELECT obj_id FROM ded)
    GROUP BY obj_id
),
recs AS (
    SELECT d.sector, d.obj_id, d.dedicator_label, d.role_form, o.provider_id, o.dataset_label, o.source_record_type,
           o.mediatype, o.edm_type, coalesce(o.hierarchy_type, '(none)') AS hierarchy_type,
           coalesce(c.dc_types, '(none)') AS dc_types, coalesce(p.path, '(none)') AS path, et.event_types,
           c.title, c.formats, v.inscription,
           v.inscription IS NOT NULL AS has_inscription,
           coalesce(regexp_matches(lower(v.inscription), 'dedica|dedi[eé]|dédi|dicat|gewidm|zugeeign|consecr|offer|d\. ?d\.|widm'), false) AS inscription_dedication_word,
           regexp_matches(lower(coalesce(c.title, '') || ' ' || coalesce(v.all_text, '')),
               'widmungsexemplar|handschriftl|eigenh\.|eigenhändig|autograph|provenienz|exlibris|ex libris|geschenk|zueignung') AS copy_word,
           regexp_matches(lower(coalesce(c.formats, '') || ' ' || coalesce(v.technique_extent, '')),
               'radierung|kupferstich|holzschnitt|stich|lithograph|druck|mezzotint|aquatinta') AS print_technique,
           dt.obj_id IS NOT NULL AS has_dedicatee
    FROM ded d
    JOIN objects o ON o.sector = d.sector AND o.obj_id = d.obj_id
    LEFT JOIN paths p ON p.obj_id = d.obj_id
    LEFT JOIN event_types et ON et.obj_id = d.obj_id
    LEFT JOIN cho c ON c.obj_id = d.obj_id
    LEFT JOIN view v ON v.obj_id = d.obj_id
    LEFT JOIN dedicatee dt ON dt.obj_id = d.obj_id
),
breakdown AS (
    SELECT 'breakdown' AS row_kind, r.sector, r.provider_id, r.dataset_label, r.source_record_type, r.mediatype,
           r.edm_type, r.hierarchy_type, r.dc_types, r.role_form, r.path, r.event_types,
           count(*) AS n_records,
           count(*) FILTER (WHERE r.has_inscription) AS n_inscription,
           count(*) FILTER (WHERE r.inscription_dedication_word) AS n_inscription_dedication_word,
           count(*) FILTER (WHERE r.copy_word) AS n_copy_word,
           count(*) FILTER (WHERE r.print_technique) AS n_print_technique,
           count(*) FILTER (WHERE r.has_dedicatee) AS n_with_dedicatee,
           min(r.obj_id) AS obj_id, NULL::VARCHAR AS title, NULL::VARCHAR AS dedicator_label,
           NULL::VARCHAR AS formats, NULL::VARCHAR AS inscription_excerpt
    FROM recs r GROUP BY ALL
),
sample AS (
    SELECT 'sample' AS row_kind, r.sector, r.provider_id, r.dataset_label, r.source_record_type, r.mediatype,
           r.edm_type, r.hierarchy_type, r.dc_types, r.role_form, r.path, r.event_types,
           1 AS n_records, r.has_inscription::INT AS n_inscription,
           r.inscription_dedication_word::INT AS n_inscription_dedication_word, r.copy_word::INT AS n_copy_word,
           r.print_technique::INT AS n_print_technique, r.has_dedicatee::INT AS n_with_dedicatee,
           r.obj_id, left(r.title, 160) AS title, r.dedicator_label, r.formats,
           left(r.inscription, 240) AS inscription_excerpt
    FROM (SELECT *,
                 CASE WHEN sector <> 6 THEN 's' || sector::VARCHAR
                      WHEN copy_word THEN 's6_copy_word'
                      WHEN dc_types NOT ILIKE '%druck%' THEN 's6_not_print'
                      WHEN inscription_dedication_word THEN 's6_inscription_dedication_word'
                      ELSE 's6_rest' END AS stratum
          FROM recs) r
    QUALIFY row_number() OVER (PARTITION BY r.stratum ORDER BY hash(r.obj_id))
            <= CASE r.stratum WHEN 's2' THEN 4 WHEN 's4' THEN 2 WHEN 's5' THEN 1 ELSE 2 END
)
SELECT u.row_kind, u.sector, sl.sector_label, u.provider_id, u.dataset_label, u.source_record_type,
       m.mediatype_label, u.edm_type, u.hierarchy_type, h.htype_label, u.dc_types, u.role_form, u.path,
       u.event_types, u.n_records, u.n_inscription, u.n_inscription_dedication_word, u.n_copy_word,
       u.n_print_technique, u.n_with_dedicatee, u.obj_id,
       'https://www.deutsche-digitale-bibliothek.de/item/' || u.obj_id AS ddb_link,
       u.title, u.dedicator_label, u.formats, u.inscription_excerpt
FROM (SELECT * FROM breakdown UNION ALL BY NAME SELECT * FROM sample) u
LEFT JOIN sector_labels sl ON sl.sector = u.sector
LEFT JOIN mediatype_labels m ON m.mediatype = u.mediatype
LEFT JOIN htype_labels h ON h.hierarchy_type = u.hierarchy_type
ORDER BY u.row_kind, u.sector, u.n_records DESC, u.obj_id
