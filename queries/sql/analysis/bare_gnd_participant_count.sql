-- bare_gnd_participant_count: for each creator / contributor / dcPublisher value whose resource is the bare GND prefix
-- (CORTEX-07), the number of DISTINCT event participants of the record whose label matches it at comma_order_nb
-- (draft 14 rule B step 2: "(...)" and "[...]" dropped on both sides, lower case, whitespace collapsed,
-- "Last, First" -> "First Last"; the key of bare_gnd_agent_event_match.sql). Rule B links only when exactly one
-- participant matches; this query measures how often that holds (bare_gnd_agent_event_match counts "at least one").
-- A participant of two events, or with two prefLabels of which one matches, counts once (distinct agent node).
-- Unit: distinct (record, property, value). Run with --root data/analysis or --root data/analysis_goethe_faust.
-- Rows: property x match bucket ('0', '1', '2+'), plus property 'all'; examples = up to 3 (obj_id: value -> n).
WITH
bare AS (
    SELECT DISTINCT obj_id, property, trim(label) AS val
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('creator', 'contributor', 'dcPublisher')
      AND regexp_matches(target_uri, '^https?://d-nb\.info/gnd/?$') AND nullif(trim(label), '') IS NOT NULL
),
bare_objs AS (SELECT DISTINCT obj_id FROM bare),
part AS (
    SELECT DISTINCT m.obj_id, p.target_uri AS agent_uri
    FROM statements m
    JOIN bare_objs USING (obj_id)
    JOIN statements p ON p.obj_id = m.obj_id AND p.class = 'Event' AND p.node_uri = m.target_uri
                         AND p.property = 'P11_had_participant'
    WHERE m.class = 'ProvidedCHO' AND m.property = 'hasMet'
),
plabel AS (
    SELECT DISTINCT s.obj_id, s.node_uri AS agent_uri, trim(s.label) AS plabel
    FROM statements s JOIN bare_objs USING (obj_id)
    WHERE s.class = 'Agent' AND s.property = 'prefLabel' AND s.label IS NOT NULL
),
cand AS (SELECT p.obj_id, p.agent_uri, l.plabel FROM part p JOIN plabel l USING (obj_id, agent_uri)),
keys AS (
    SELECT s,
           CASE WHEN strpos(nb, ',') > 0 THEN trim(substr(nb, strpos(nb, ',') + 1)) || ' ' || trim(substr(nb, 1, strpos(nb, ',') - 1)) ELSE nb END AS k
    FROM (SELECT s, trim(regexp_replace(regexp_replace(lower(s), '\([^)]*\)|\[[^\]]*\]', ' ', 'g'), '\s+', ' ', 'g')) AS nb
          FROM (SELECT DISTINCT val AS s FROM bare UNION SELECT DISTINCT plabel FROM cand))
),
per_value AS (
    SELECT b.obj_id, b.property, b.val,
           count(DISTINCT c.agent_uri) FILTER (WHERE kb.k = kc.k AND kb.k <> '') AS n_match
    FROM bare b
    JOIN keys kb ON kb.s = b.val
    LEFT JOIN cand c ON c.obj_id = b.obj_id
    LEFT JOIN keys kc ON kc.s = c.plabel
    GROUP BY b.obj_id, b.property, b.val
),
bucketed AS (
    SELECT *, CASE WHEN n_match = 0 THEN '0' WHEN n_match = 1 THEN '1' ELSE '2+' END AS bucket FROM per_value
)
SELECT coalesce(property, 'all') AS property, bucket,
       count(*) AS n_values, count(DISTINCT obj_id) AS n_records,
       array_to_string(list(obj_id || ': ' || val || ' -> ' || n_match ORDER BY hash(obj_id || val))[1:3], ' | ') AS examples
FROM bucketed
GROUP BY GROUPING SETS ((property, bucket), (bucket))
ORDER BY property NULLS FIRST, bucket;
