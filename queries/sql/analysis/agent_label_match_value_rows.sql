-- agent_label_match_value_rows: oracle counters for GeMeA sprint-01 draft 34 (gemea #37; comments/34-20261215.md,
-- approved 2026-12-15): the draft's cascade (exact -> comma_order -> value_nb, a tie stops it) counted per value ROW,
-- the way the transform counts (agent_label match_<property>_<key>, tie_<property>, miss_<property>), not per distinct
-- (record, property, name) as agent_label_match_name_order.sql does. A name that occurs twice in one record counts twice.
-- Value: a ProvidedCHO creator / contributor row with value_kind literal and a non-empty trimmed name (no resource).
-- Not counted: bare-prefix values that draft 14 rule B leaves unresolved (also in the draft's scope); their number
-- depends on B's participant match and comes from the run stats.
-- Candidates and keys: as in agent_label_match_name_order.sql (GND with ID or DDB organisation Agents of the record;
-- IRIs as http, no trailing slash; value_nb drops brackets on the value only).
-- Output: one row per sector x property x outcome (match_exact, match_comma_order, match_value_nb, tie, miss), plus
-- sector 0 = all. Run with --root data/analysis_goethe_faust (oracle run) or data/analysis.
WITH
lit AS (
    SELECT row_number() OVER () AS rid, sector::INTEGER AS sector, obj_id, property, trim(label) AS literal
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
    SELECT l.rid, l.key_kind, count(DISTINCT a.target) AS n_targets
    FROM keyed_lit l LEFT JOIN keyed_agents a ON a.obj_id = l.obj_id AND a.key_kind = l.key_kind AND a.k = l.k
    GROUP BY ALL
),
decided AS (
    SELECT l.rid, l.sector, l.property,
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
rows AS (
    SELECT sector, property, outcome FROM decided
    UNION ALL
    SELECT 0, property, outcome FROM decided
)
SELECT sector,
       coalesce((SELECT sector_label FROM sector_labels s WHERE s.sector = r.sector), 'All sectors') AS sector_label,
       property, outcome, count(*) AS n_rows
FROM rows r
GROUP BY ALL
ORDER BY sector, property, outcome;
