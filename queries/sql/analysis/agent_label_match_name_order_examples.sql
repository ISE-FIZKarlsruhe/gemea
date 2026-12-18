-- agent_label_match_name_order_examples: example values for the draft 34 spec (gemea #37): per class of outcome,
-- up to 5 values with their targets. Same CTEs as agent_label_match_name_order.sql. Classes: comma_only (miss under
-- exact, match under comma_order), nb_only (miss under comma_order, match under comma_order_nb), tie (tie under
-- comma_order_nb), nb_only_both_sides (matched only when the
-- Agent's brackets are dropped too). Run with --root data/analysis_goethe_faust.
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
    SELECT l.sector, l.obj_id, l.property, l.literal, l.key_kind, count(DISTINCT a.target) AS n_targets,
           string_agg(DISTINCT a.target, ' | ') AS targets
    FROM keyed_lit l LEFT JOIN keyed_agents a ON a.obj_id = l.obj_id AND a.key_kind = l.key_kind AND a.k = l.k
    GROUP BY ALL
),
wide AS (
    SELECT sector, obj_id, property, literal,
           max(n_targets) FILTER (WHERE key_kind = 'exact') AS n_exact,
           max(n_targets) FILTER (WHERE key_kind = 'comma_order') AS n_comma,
           max(n_targets) FILTER (WHERE key_kind = 'comma_order_nb') AS n_nb,
           max(n_targets) FILTER (WHERE key_kind = 'value_nb') AS n_value_nb,
           max(targets) FILTER (WHERE key_kind = 'comma_order_nb') AS targets_nb,
           max(targets) FILTER (WHERE key_kind = 'value_nb') AS targets_value_nb
    FROM judged GROUP BY ALL
),
classed AS (
    SELECT *, CASE WHEN n_exact = 0 AND n_comma = 1 THEN 'comma_only'
                   WHEN n_comma = 0 AND n_nb = 1 AND n_value_nb = 0 THEN 'nb_only_both_sides'
                   WHEN n_comma = 0 AND n_nb = 1 THEN 'nb_only'
                   WHEN n_nb > 1 THEN 'tie' END AS outcome
    FROM wide
)
SELECT outcome, sector, obj_id, property, literal, n_exact, n_comma, n_nb, n_value_nb, targets_nb, targets_value_nb
FROM classed WHERE outcome IS NOT NULL
QUALIFY row_number() OVER (PARTITION BY outcome ORDER BY obj_id, literal) <= 5
ORDER BY outcome, obj_id;
