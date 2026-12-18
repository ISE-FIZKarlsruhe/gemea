-- contributor_role_in_value: per sector, are agent roles held inside dc:contributor (and dc:creator) values rather than
-- Run with --root data/analysis.
-- Value = one ProvidedCHO creator / contributor statement; its text = the statement label, else the target Agent's
-- prefLabel (the role sits in the statement label, not in the Agent prefLabel; faust_examples_type_fields.sql).
-- Role in value = a "(...)" or "[...]" part that is not date-like, or a role word anywhere in the text:
-- fotograf|photograph|hrsg|herausgeber|editor|bearb|übers|translat|illustr|zeichner|komponist|composer|stecher|
-- drucker|verlag|verleger|publisher|mitarb|autor|author|regie|director|sprecher|kamera|maler|lithogr|kartogr|
-- vorbesitz|widmungs|dedikat|schreiber|interpret|sänger|dirig|arrang|kompil|red\.|redakt
-- Typed role = the record has an Event with P11_had_participant (the event's hasType carries the role).
-- Output: one row per sector plus a total row (sector NULL, label 'All').
WITH agent_names AS (
    SELECT obj_id, node_uri, min(label) AS label
    FROM statements WHERE class = 'Agent' AND property = 'prefLabel' AND label IS NOT NULL
    GROUP BY ALL
),
vals AS (
    SELECT s.sector, s.obj_id, s.property, lower(coalesce(nullif(trim(s.label), ''), a.label, '')) AS txt
    FROM statements s LEFT JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')
),
flagged AS (
    SELECT sector, obj_id, property, txt <> '' AS non_empty,
           list_filter(regexp_extract_all(txt, '[(\[]([^()\[\]]*)[)\]]', 1),
                       p -> trim(p) <> '' AND NOT regexp_matches(trim(p), '^(ca\.?\s*)?[0-9][0-9 ?./\-–]*$')) <> []
           OR regexp_matches(txt, 'fotograf|photograph|hrsg|herausgeber|editor|bearb|übers|translat|illustr|zeichner|komponist|composer|stecher|drucker|verlag|verleger|publisher|mitarb|autor|author|regie|director|sprecher|kamera|maler|lithogr|kartogr|vorbesitz|widmungs|dedikat|schreiber|interpret|sänger|dirig|arrang|kompil|red\.|redakt')
           AS has_role
    FROM vals
),
event_rec AS (
    SELECT DISTINCT obj_id FROM statements WHERE class = 'Event' AND property = 'P11_had_participant'
),
rec AS (
    SELECT o.sector, o.obj_id,
           bool_or(f.property = 'contributor' AND f.non_empty) AS has_contrib,
           bool_or(f.property = 'creator' AND f.non_empty) AS has_creator,
           bool_or(f.property = 'contributor' AND f.has_role) AS contrib_role,
           count(*) FILTER (WHERE f.property = 'contributor' AND f.non_empty) AS n_contrib_vals,
           count(*) FILTER (WHERE f.property = 'contributor' AND f.has_role) AS n_contrib_role_vals,
           count(*) FILTER (WHERE f.property = 'creator' AND f.non_empty) AS n_creator_vals,
           count(*) FILTER (WHERE f.property = 'creator' AND f.has_role) AS n_creator_role_vals,
           e.obj_id IS NOT NULL AS has_event_role
    FROM objects o
    LEFT JOIN flagged f ON f.obj_id = o.obj_id
    LEFT JOIN event_rec e ON e.obj_id = o.obj_id
    GROUP BY o.sector, o.obj_id, e.obj_id
),
agg AS (
    SELECT sector, count(*) AS n_records,
           count(*) FILTER (WHERE has_contrib) AS rec_contributor,
           count(*) FILTER (WHERE has_creator) AS rec_creator,
           count(*) FILTER (WHERE has_event_role) AS rec_event_participant,
           count(*) FILTER (WHERE contrib_role) AS rec_contributor_role_in_value,
           sum(n_contrib_vals) AS contributor_values,
           sum(n_contrib_role_vals) AS contributor_values_role,
           sum(n_creator_vals) AS creator_values,
           sum(n_creator_role_vals) AS creator_values_role
    FROM rec GROUP BY GROUPING SETS ((sector), ())
)
SELECT a.sector, coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector = a.sector), 'All') AS sector_label,
       n_records, rec_contributor, rec_creator, rec_event_participant, rec_contributor_role_in_value,
       contributor_values, contributor_values_role,
       round(100.0 * contributor_values_role / nullif(contributor_values, 0), 2) AS pct_contributor_values_role,
       creator_values, creator_values_role,
       round(100.0 * creator_values_role / nullif(creator_values, 0), 2) AS pct_creator_values_role
FROM agg a ORDER BY a.sector NULLS LAST;
