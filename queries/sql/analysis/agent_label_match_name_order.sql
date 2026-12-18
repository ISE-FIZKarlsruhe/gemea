-- agent_label_match_name_order: Decision 7 step 2 (label match in the record) under three keys, with ties, for the
-- behavioural spec of GeMeA sprint-01 draft 34 (gemea #37; comments/34-20261215.md). Extends
-- literal_agent_event_match.sql (exact / comma_order over GND Agents) with DDB organisation Agents, the bracket-dropped
-- key of draft 14 rule B, and the number of distinct target IRIs per value (tie = more than one).
-- Value: distinct (record, property, trimmed label) of a ProvidedCHO creator / contributor with value_kind literal.
-- Candidates: the record's edm:Agent nodes whose node IRI is a GND IRI with an ID or a DDB organisation IRI (the
-- target rule of build_agent_link_table.py), keyed by each prefLabel; IRIs compared as http, no trailing slash.
-- Keys (each on both sides):
--   exact           trimmed string (today's resolve_agent);
--   comma_order     lower case, whitespace collapsed, "Last, First" -> "First Last" (split at the first comma);
--   comma_order_nb  comma_order after dropping "( … )" and "[ … ]" parts on both sides (draft 14 rule B; 12-12 update:
--                   role and activity stripped before matching);
--   value_nb        brackets dropped on the value only, the Agent prefLabel keyed by comma_order with its brackets
--                   kept, so qualifiers such as "(Firma)" or "(Mediathek)" still tell two Agents apart.
-- Outcome per key: match (exactly one target IRI), tie (two or more), miss (none).
-- key_kind 'cascade': exact first; only on a miss comma_order; only on a miss comma_order_nb; a tie stops the
-- cascade (no fall-through), so a value matched exactly is never lost to a tie of a looser key.
-- key_kind 'cascade_value_nb': the same cascade with value_nb as its third step.
-- One row per sector x property x key, plus sector 0 = all. Run with --root data/analysis or data/analysis_goethe_faust.
WITH
lit AS (
    SELECT DISTINCT sector::INTEGER AS sector, obj_id, property, trim(label) AS literal
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('creator', 'contributor')
      AND value_kind = 'literal' AND label IS NOT NULL AND trim(label) <> ''
),
lit_objs AS (SELECT DISTINCT obj_id FROM lit),
agents AS (
    SELECT DISTINCT a.obj_id,
           regexp_replace(regexp_replace(a.node_uri, '^https://', 'http://'), '/$', '') AS target,
           trim(a.label) AS plabel
    FROM statements a JOIN lit_objs USING (obj_id)
    WHERE a.class = 'Agent' AND a.property = 'prefLabel' AND a.label IS NOT NULL AND trim(a.label) <> ''
      AND (regexp_matches(a.node_uri, '^https?://d-nb\.info/gnd/[0-9]+[0-9Xx]?(-[0-9Xx])?/?$')
        OR regexp_matches(a.node_uri, '^https?://www\.deutsche-digitale-bibliothek\.de/organization/[A-Z2-7]{32}/?$'))
),
keyed_lit AS (
    SELECT l.*, k.key_kind, k.k FROM lit l,
    LATERAL (SELECT unnest(['exact', 'comma_order', 'comma_order_nb', 'value_nb']) AS key_kind,
                    unnest([l.literal,
                            CASE WHEN strpos(lo, ',') > 0
                                 THEN trim(substr(lo, strpos(lo, ',') + 1)) || ' ' || trim(substr(lo, 1, strpos(lo, ',') - 1))
                                 ELSE lo END,
                            CASE WHEN strpos(nb, ',') > 0
                                 THEN trim(substr(nb, strpos(nb, ',') + 1)) || ' ' || trim(substr(nb, 1, strpos(nb, ',') - 1))
                                 ELSE nb END,
                            CASE WHEN strpos(nb, ',') > 0
                                 THEN trim(substr(nb, strpos(nb, ',') + 1)) || ' ' || trim(substr(nb, 1, strpos(nb, ',') - 1))
                                 ELSE nb END]) AS k
            FROM (SELECT regexp_replace(lower(l.literal), '\s+', ' ', 'g') AS lo,
                         trim(regexp_replace(regexp_replace(lower(l.literal), '\([^)]*\)|\[[^\]]*\]', ' ', 'g'),
                                             '\s+', ' ', 'g')) AS nb)) k
),
keyed_agents AS (
    SELECT a.obj_id, a.target, k.key_kind, k.k FROM agents a,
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
    SELECT l.sector, l.obj_id, l.property, l.literal, l.key_kind, count(DISTINCT a.target) AS n_targets
    FROM keyed_lit l LEFT JOIN keyed_agents a ON a.obj_id = l.obj_id AND a.key_kind = l.key_kind AND a.k = l.k
    GROUP BY ALL
),
cascade AS (
    SELECT sector, obj_id, property, literal, 'cascade' AS key_kind,
           CASE WHEN max(n_targets) FILTER (WHERE key_kind = 'exact') > 0
                    THEN max(n_targets) FILTER (WHERE key_kind = 'exact')
                WHEN max(n_targets) FILTER (WHERE key_kind = 'comma_order') > 0
                    THEN max(n_targets) FILTER (WHERE key_kind = 'comma_order')
                ELSE max(n_targets) FILTER (WHERE key_kind = 'comma_order_nb') END AS n_targets
    FROM judged GROUP BY sector, obj_id, property, literal
),
cascade_v AS (
    SELECT sector, obj_id, property, literal, 'cascade_value_nb' AS key_kind,
           CASE WHEN max(n_targets) FILTER (WHERE key_kind = 'exact') > 0
                    THEN max(n_targets) FILTER (WHERE key_kind = 'exact')
                WHEN max(n_targets) FILTER (WHERE key_kind = 'comma_order') > 0
                    THEN max(n_targets) FILTER (WHERE key_kind = 'comma_order')
                ELSE max(n_targets) FILTER (WHERE key_kind = 'value_nb') END AS n_targets
    FROM judged GROUP BY sector, obj_id, property, literal
),
all_keys AS (
    SELECT sector, property, key_kind, n_targets FROM judged
    UNION ALL
    SELECT sector, property, key_kind, n_targets FROM cascade
    UNION ALL
    SELECT sector, property, key_kind, n_targets FROM cascade_v
),
rows AS (
    SELECT sector, property, key_kind, n_targets FROM all_keys
    UNION ALL
    SELECT 0, property, key_kind, n_targets FROM all_keys
)
SELECT sector,
       coalesce((SELECT sector_label FROM sector_labels s WHERE s.sector = r.sector), 'All sectors') AS sector_label,
       property, key_kind,
       count(*) AS n_values,
       count(*) FILTER (WHERE n_targets = 1) AS n_match,
       count(*) FILTER (WHERE n_targets > 1) AS n_tie,
       count(*) FILTER (WHERE n_targets = 0) AS n_miss
FROM rows r
GROUP BY ALL
ORDER BY sector, property, key_kind;
