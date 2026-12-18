-- concept_link_state: per concept (Agent, Subject, Place, Object Type), how many objects carry their values as URIs,
-- as literals, or both, and from which URI source;
-- (2026-12-01) and the "linked" column of the TD-015 test table.
-- Concepts (definitions of the TD-015 CQ session, cqs-D65 draft):
--   Agent        ProvidedCHO creator, contributor; Event P11_had_participant of an Event the CHO's hasMet points to
--   Subject      ProvidedCHO dcSubject, dcTermsSubject, dcTermSubject (the misspelt key is an exact copy of
--                dcTermsSubject, CORTEX-03; values are deduplicated, so it adds nothing)
--   Place        ProvidedCHO spatial, currentLocation; Event happenedAt of an Event the CHO's hasMet points to
--   Object Type  ProvidedCHO dcType (Event hasType is the event type, not counted)
-- Value: one per object x concept x value name (lower-cased trimmed label, or the URI when there is no label), so the
-- same subject given as a literal under dcSubject and as a GND node under dcTermsSubject counts once, as a URI.
-- A value is a URI when any of its forms is value_kind node_ext or ext_uri; its source is target_ns (gnd, wd,
-- geonames, tgn, aat, …); Getty web-page URLs count as their vocabulary (vocab.getty.edu/page/aat/ = aat,
-- page/tgn/ = tgn; any other URI is
-- "other" (e.g. openstreetmap.org, DDB-minted deutsche-digitale-bibliothek.de/edm/ URIs, id.loc.gov); a value linked
-- to two sources takes the first alphabetically. node_int values (an internal
-- node with a label but no URI) and literals are literal. dangling_id values (no node, no label) are left out.
-- link_state per object x concept: uri_only (every value a URI), mixed, literal_only, none (no value at all).
-- uri_source: the one source of the object's URI values, "several" when they come from more than one, NULL for
-- literal_only and none. n_objects_provider: all objects of the provider in the sector (denominator).
-- Run with --root data/analysis (or data/analysis_goethe_faust).
WITH
met AS (
    SELECT DISTINCT obj_id, target_uri FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'hasMet' AND value_kind = 'node_int'
),
raw AS (
    SELECT sector, obj_id,
           CASE WHEN property IN ('creator', 'contributor') THEN 'Agent'
                WHEN property IN ('dcSubject', 'dcTermsSubject', 'dcTermSubject') THEN 'Subject'
                WHEN property IN ('spatial', 'currentLocation') THEN 'Place'
                ELSE 'Object Type' END AS concept,
           value_kind, label, target_uri, target_ns, uri_base
    FROM statements
    WHERE class = 'ProvidedCHO'
      AND property IN ('creator', 'contributor', 'dcSubject', 'dcTermsSubject', 'dcTermSubject', 'spatial',
                       'currentLocation', 'dcType')
    UNION ALL
    SELECT e.sector, e.obj_id, CASE e.property WHEN 'P11_had_participant' THEN 'Agent' ELSE 'Place' END,
           e.value_kind, e.label, e.target_uri, e.target_ns, e.uri_base
    FROM statements e SEMI JOIN met m ON m.obj_id = e.obj_id AND m.target_uri = e.node_uri
    WHERE e.class = 'Event' AND e.property IN ('P11_had_participant', 'happenedAt')
),
vals AS (
    SELECT sector, obj_id, concept,
           CASE WHEN value_kind IN ('node_ext', 'ext_uri')
                THEN coalesce(target_ns,
                              CASE WHEN target_uri ILIKE '%vocab.getty.edu/page/aat/%' THEN 'aat'
                                   WHEN target_uri ILIKE '%vocab.getty.edu/page/tgn/%' THEN 'tgn'
                                   WHEN target_uri ILIKE '%wikidata.org/wiki/Q%' THEN 'wd' END,
                              'other')
                END AS uri_source,
           coalesce(nullif(lower(trim(label)), ''),
                    CASE WHEN value_kind IN ('node_ext', 'ext_uri') THEN target_uri END) AS value_key
    FROM raw
    WHERE value_kind IN ('literal', 'node_int', 'node_ext', 'ext_uri')
),
per_value AS (
    SELECT sector, obj_id, concept, value_key, min(uri_source) AS uri_source
    FROM vals WHERE value_key IS NOT NULL GROUP BY ALL
),
per_object AS (
    SELECT sector, obj_id, concept,
           CASE WHEN bool_and(uri_source IS NOT NULL) THEN 'uri_only'
                WHEN bool_or(uri_source IS NOT NULL) THEN 'mixed'
                ELSE 'literal_only' END AS link_state,
           CASE WHEN count(DISTINCT uri_source) = 1 THEN min(uri_source)
                WHEN count(DISTINCT uri_source) > 1 THEN 'several' END AS uri_source
    FROM per_value GROUP BY ALL
),
counts AS (
    SELECT o.sector::INTEGER AS sector, o.provider_id, p.concept, p.link_state, p.uri_source, count(*) AS n_objects
    FROM per_object p JOIN objects o ON o.sector = p.sector AND o.obj_id = p.obj_id
    GROUP BY ALL
),
totals AS (
    SELECT sector::INTEGER AS sector, provider_id, count(*) AS n_objects_provider FROM objects GROUP BY ALL
),
concepts AS (
    SELECT * FROM (VALUES ('Agent'), ('Subject'), ('Place'), ('Object Type')) AS t(concept)
),
none AS (
    SELECT t.sector, t.provider_id, c.concept, 'none' AS link_state, NULL::VARCHAR AS uri_source,
           t.n_objects_provider - coalesce(sum(k.n_objects), 0) AS n_objects
    FROM totals t CROSS JOIN concepts c
    LEFT JOIN counts k ON k.sector = t.sector AND k.provider_id IS NOT DISTINCT FROM t.provider_id
                          AND k.concept = c.concept
    GROUP BY t.sector, t.provider_id, c.concept, t.n_objects_provider
),
names AS (
    SELECT provider_id, min(value) AS provider_name FROM providers
    WHERE json_path = 'provider-info.provider-name' GROUP BY provider_id
)
SELECT u.concept, u.sector, l.sector_label, u.provider_id, n.provider_name, u.link_state, u.uri_source,
       u.n_objects, t.n_objects_provider
FROM (SELECT * FROM counts UNION ALL SELECT * FROM none) u
JOIN totals t ON t.sector = u.sector AND t.provider_id IS NOT DISTINCT FROM u.provider_id
LEFT JOIN names n ON n.provider_id = u.provider_id
LEFT JOIN sector_labels l ON l.sector = u.sector
WHERE u.n_objects > 0
ORDER BY u.concept, u.sector, u.provider_id, u.link_state, u.uri_source
