-- contributor_event_types: for GeMeA sprint-01 draft 35 (gemea #38; comments/35-20261215.md), the LIDO
-- event types a contributor's IRI takes part in within its record, as the transform's event dispatch sees them.
-- Contributor rows of the ProvidedCHO, two sources:
--   delivered  the value's resource (first blank-separated token of target_uri, as primary_resource in emitters.py);
--   matched    a literal name that draft 34's cascade (exact -> comma_order -> value_nb, candidates the record's GND
--              with ID / DDB organisation Agents; agent_label_match_value_rows.sql) links to one Agent; the resource
--              is that Agent's node IRI as delivered (draft 34 rule 5).
-- Participants: every Event of the record, as event_participant_index takes them (not only the Events hasMet names); its
-- P11_had_participant target_uri compared by exact string with the contributor's resource (the transform's lookup);
-- the event type is the Event's hasType target_uri. Literal names that do not match are left out.
-- Output: sector x source x n_types (0, 1, 2, 3+) x the record's distinct event types of that participant
-- (sorted, '|'-joined; '' when none) -> n_rows; plus sector 0 = all. Run with --root data/analysis or
-- data/analysis_goethe_faust.
WITH
lit AS (
    SELECT row_number() OVER () AS rid, sector::INTEGER AS sector, obj_id, property, trim(label) AS literal
    FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'contributor'
      AND value_kind = 'literal' AND label IS NOT NULL AND trim(label) <> ''
),
lit_objs AS (SELECT DISTINCT obj_id FROM lit),
agents AS (
    SELECT DISTINCT a.obj_id,
           regexp_replace(regexp_replace(a.node_uri, '^https://', 'http://'), '/$', '') AS target,
           a.node_uri AS about,
           trim(a.label) AS plabel
    FROM statements a JOIN lit_objs USING (obj_id)
    WHERE a.class = 'Agent' AND a.property = 'prefLabel' AND a.label IS NOT NULL AND trim(a.label) <> ''
      AND (regexp_matches(a.node_uri, '^https?://d-nb\.info/gnd/[0-9]+[0-9Xx]?(-[0-9Xx])?/?$')
        OR regexp_matches(a.node_uri, '^https?://www\.deutsche-digitale-bibliothek\.de/organization/[A-Z2-7]{32}/?$'))
),
keyed_lit AS (
    SELECT l.*, k.key_kind, k.k FROM lit l,
    LATERAL (SELECT unnest(['exact', 'comma_order', 'value_nb']) AS key_kind,
                    unnest([l.literal,
                            CASE WHEN strpos(lo, ',') > 0
                                 THEN trim(substr(lo, strpos(lo, ',') + 1)) || ' ' || trim(substr(lo, 1, strpos(lo, ',') - 1))
                                 ELSE lo END,
                            CASE WHEN strpos(nb, ',') > 0
                                 THEN trim(substr(nb, strpos(nb, ',') + 1)) || ' ' || trim(substr(nb, 1, strpos(nb, ',') - 1))
                                 ELSE nb END]) AS k
            FROM (SELECT regexp_replace(lower(l.literal), '\s+', ' ', 'g') AS lo,
                         trim(regexp_replace(regexp_replace(lower(l.literal), '\([^)]*\)|\[[^\]]*\]', ' ', 'g'),
                                             '\s+', ' ', 'g')) AS nb)) k
),
keyed_agents AS (
    SELECT a.obj_id, a.target, a.about, k.key_kind, k.k FROM agents a,
    LATERAL (SELECT unnest(['exact', 'comma_order', 'comma_order_nb', 'value_nb']) AS key_kind,
                    unnest([a.plabel,
                            CASE WHEN strpos(lo, ',') > 0
                                 THEN trim(substr(lo, strpos(lo, ',') + 1)) || ' ' || trim(substr(lo, 1, strpos(lo, ',') - 1))
                                 ELSE lo END,
                            CASE WHEN strpos(nb, ',') > 0
                                 THEN trim(substr(nb, strpos(nb, ',') + 1)) || ' ' || trim(substr(nb, 1, strpos(nb, ',') - 1))
                                 ELSE nb END,
                            CASE WHEN strpos(lo, ',') > 0
                                 THEN trim(substr(lo, strpos(lo, ',') + 1)) || ' ' || trim(substr(lo, 1, strpos(lo, ',') - 1))
                                 ELSE lo END]) AS k
            FROM (SELECT regexp_replace(lower(a.plabel), '\s+', ' ', 'g') AS lo,
                         trim(regexp_replace(regexp_replace(lower(a.plabel), '\([^)]*\)|\[[^\]]*\]', ' ', 'g'),
                                             '\s+', ' ', 'g')) AS nb)) k
    WHERE k.k <> ''
),
judged AS (
    SELECT l.rid, l.key_kind, count(DISTINCT a.target) AS n_targets, min(a.about) AS about
    FROM keyed_lit l LEFT JOIN keyed_agents a ON a.obj_id = l.obj_id AND a.key_kind = l.key_kind AND a.k = l.k
    GROUP BY ALL
),
decided AS (
    SELECT l.rid, l.sector, l.obj_id, l.property,
           CASE WHEN e.n_targets = 1 THEN e.about WHEN e.n_targets > 1 THEN NULL
                WHEN c.n_targets = 1 THEN c.about WHEN c.n_targets > 1 THEN NULL
                WHEN v.n_targets = 1 THEN v.about END AS about,
           CASE WHEN e.n_targets = 1 THEN 'match_exact'
                WHEN e.n_targets > 1 THEN 'tie'
                WHEN c.n_targets = 1 THEN 'match_comma_order'
                WHEN c.n_targets > 1 THEN 'tie'
                WHEN v.n_targets = 1 THEN 'match_value_nb'
                WHEN v.n_targets > 1 THEN 'tie'
                ELSE 'miss' END AS outcome
    FROM lit l
    JOIN judged e ON e.rid = l.rid AND e.key_kind = 'exact'
    JOIN judged c ON c.rid = l.rid AND c.key_kind = 'comma_order'
    JOIN judged v ON v.rid = l.rid AND v.key_kind = 'value_nb'
),
contrib AS (
    SELECT sector::INTEGER AS sector, obj_id, 'delivered' AS source,
           split_part(trim(target_uri), ' ', 1) AS about
    FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'contributor' AND target_uri IS NOT NULL AND trim(target_uri) <> ''
    UNION ALL
    SELECT sector, obj_id, 'matched', about FROM decided WHERE about IS NOT NULL
),
contrib_objs AS (SELECT DISTINCT obj_id FROM contrib),
ev_type AS (
    SELECT obj_id, node_uri AS event, target_uri AS etype
    FROM statements JOIN contrib_objs USING (obj_id)
    WHERE class = 'Event' AND property = 'hasType' AND target_uri IS NOT NULL
),
part AS (
    SELECT p.obj_id, trim(p.target_uri) AS about, t.etype
    FROM statements p JOIN contrib_objs USING (obj_id)
    JOIN ev_type t ON t.obj_id = p.obj_id AND t.event = p.node_uri
    WHERE p.class = 'Event' AND p.property = 'P11_had_participant' AND p.target_uri IS NOT NULL
),
part_types AS (
    SELECT obj_id, about, count(DISTINCT etype) AS n_types,
           string_agg(DISTINCT replace(etype, 'http://terminology.lido-schema.org/', ''), '|' ORDER BY
                      replace(etype, 'http://terminology.lido-schema.org/', '')) AS etypes
    FROM part GROUP BY obj_id, about
),
judged_c AS (
    SELECT c.sector, c.source,
           CASE WHEN coalesce(pt.n_types, 0) >= 3 THEN '3+' ELSE coalesce(pt.n_types, 0)::VARCHAR END AS n_types,
           coalesce(pt.etypes, '') AS etypes
    FROM contrib c LEFT JOIN part_types pt ON pt.obj_id = c.obj_id AND pt.about = c.about
),
rows AS (
    SELECT * FROM judged_c
    UNION ALL
    SELECT 0, source, n_types, etypes FROM judged_c
)
SELECT sector,
       coalesce((SELECT sector_label FROM sector_labels s WHERE s.sector = r.sector), 'All sectors') AS sector_label,
       source, n_types, etypes, count(*) AS n_rows
FROM rows r
GROUP BY ALL
ORDER BY sector, source, n_types, n_rows DESC;
