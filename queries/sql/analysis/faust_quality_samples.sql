-- faust_quality_samples: a few Goethe-Faust records per counted quality defect, grouped by quality layer,
-- for the proof of concept of TD-048 (metadata-quality frequencies) before the whole-corpus run.
-- Not a count: up to 3 records per defect, at most one per sector first, picked by a fixed hash order
-- (seed 'faust-poc-1'), so reruns pick the same records.
-- Goethe-Faust subset: ../goethe-faust/data/ids-all-goethe-faust.txt (one obj_id per line).
-- 3 mocho -> GND). Defect definitions as in ddb_issue_counts.sql where they exist there.
--   CORTEX-03 dcTermSubject typo      layer 1  ProvidedCHO values under the misspelt key dcTermSubject
--   CORTEX-05 concatenated URIs       layer 1  same rule as concatenated_uris.sql
--   CORTEX-08 space in URI            layer 1  target or node URI containing a blank
--   DDBEDM-04 literal-only agent ctx  layer 2  Agent placeOfBirth / placeOfDeath / professionOrOccupation as literal
--   DDBEDM-06 hasMet event tokens     layer 2  CHO hasMet value with no node in the record
--   DDBEDM-10 unlinked Events         layer 2  Event node that no hasMet of the record points to
--   DDBEDM-14 parallel paths          layer 2  record names agents on both the shortcut (creator / contributor)
--                                              and the canonical event path; "agree" = at least one shared name key
--   DDBEDM-15 one agent several nodes layer 3  two or more Agent nodes of one record share a name key
--   CORTEX-07 GND prefix without ID   layer 3  value is the bare GND namespace
--   CORTEX-12 GND http and https      layer 3  GND URI with https (the http form is the common one)
-- No Goethe-Faust hits (2026-11-28 run): DDBEDM-04 (no Agent placeOfBirth / placeOfDeath /
-- professionOrOccupation statements in the subset) and DDBEDM-06 (every hasMet of the subset resolves to
-- a node); both stay in the query so a later subset or corpus run shows them.
-- Not sampled: CORTEX-01 occuredAt typo (the cortex key itself, so every Event carries it).
-- DDBEDM-14 / DDBEDM-15 rules added 2026-11-28 (name key, not GND identity; a proposal to check).
WITH faust AS (
    SELECT DISTINCT trim(column0) AS obj_id
    FROM read_csv('../goethe-faust/data/ids-all-goethe-faust.txt', header = false, all_varchar = true)
),
st AS (
    SELECT s.* FROM statements s SEMI JOIN faust f ON f.obj_id = s.obj_id
),
met AS (
    SELECT sector, obj_id, target_uri, value_kind FROM st
    WHERE class = 'ProvidedCHO' AND property = 'hasMet' AND target_uri IS NOT NULL
),
events AS (
    SELECT DISTINCT sector, obj_id, node_uri FROM st WHERE class = 'Event' AND node_uri IS NOT NULL
),
-- Agent name key: parenthesised parts (roles, life dates) dropped, then lower-case letter/digit tokens, sorted, so "Goethe, Johann Wolfgang von" and
-- "Johann Wolfgang von Goethe" share one key.
agent_names AS (
    SELECT sector, obj_id, node_uri, min(label) AS label
    FROM st WHERE class = 'Agent' AND property = 'prefLabel' AND label IS NOT NULL
    GROUP BY ALL
),
agent_keys AS (
    SELECT *, array_to_string(list_sort(list_filter(
               string_split(regexp_replace(regexp_replace(lower(label), '\([^)]*\)', ' ', 'g'), '[^\p{L}\p{N}]+', ' ', 'g'), ' '), x -> x <> '')), ' ') AS k
    FROM agent_names
),
-- DDBEDM-14 agent-role group (ddbedm-crosswalk section 3): shortcut = CHO creator / contributor
-- (literal or Agent node), canonical = hasMet -> Event -> P11_had_participant -> Agent node.
path_names AS (
    SELECT s.sector, s.obj_id, 's' AS path, coalesce(a.label, s.label) AS nm
    FROM st s LEFT JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')
    UNION ALL
    SELECT s.sector, s.obj_id, 'c', a.label
    FROM st s JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'Event' AND s.property = 'P11_had_participant'
),
path_keys AS (
    SELECT DISTINCT sector, obj_id, path, nm,
           array_to_string(list_sort(list_filter(
               string_split(regexp_replace(regexp_replace(lower(nm), '\([^)]*\)', ' ', 'g'), '[^\p{L}\p{N}]+', ' ', 'g'), ' '), x -> x <> '')), ' ') AS k
    FROM path_names WHERE nm IS NOT NULL
),
both_paths AS (
    SELECT sector, obj_id,
           bool_or(k IN (SELECT k FROM path_keys c WHERE c.obj_id = p.obj_id AND c.path = 'c')) AS agree,
           string_agg(DISTINCT path || ':' || nm, ' | ') AS names
    FROM path_keys p WHERE path = 's'
      AND obj_id IN (SELECT obj_id FROM path_keys WHERE path = 'c')
    GROUP BY ALL
),
-- DDBEDM-15: several Agent nodes of one record share a name key.
dup_agents AS (
    SELECT sector, obj_id, k, count(DISTINCT node_uri) AS n_nodes,
           string_agg(DISTINCT label, ' | ') AS labels
    FROM agent_keys WHERE k <> ''
    GROUP BY ALL HAVING count(DISTINCT node_uri) > 1
),
hits AS (
    SELECT 'CORTEX-03' AS defect, sector, obj_id, class, property, coalesce(target_uri, label) AS value
    FROM st WHERE class = 'ProvidedCHO' AND property = 'dcTermSubject'
    UNION ALL
    SELECT 'CORTEX-05', sector, obj_id, class, property, target_uri
    FROM st
    WHERE target_uri LIKE 'http%http%'
      AND regexp_matches(target_uri, '^https?://.+https?://')
      AND NOT regexp_matches(regexp_extract(target_uri, '^(https?://.+?)([\s;,|]*)https?://', 1), '[?=]')
      AND regexp_matches(regexp_extract(target_uri, '^(https?://.+?)([\s;,|]*)https?://', 1), '[0-9X]/?$')
    UNION ALL
    SELECT 'CORTEX-08', sector, obj_id, class, property, u AS value
    FROM (SELECT *, coalesce(target_uri, node_uri) AS u FROM st)
    WHERE u LIKE 'http%' AND trim(u) LIKE '% %'          -- a blank inside, not only at the ends
      AND NOT regexp_matches(u, '^https?://.+https?://') -- concatenations are CORTEX-05
    UNION ALL
    SELECT 'DDBEDM-04', sector, obj_id, class, property, label
    FROM st
    WHERE class = 'Agent' AND property IN ('placeOfBirth', 'placeOfDeath', 'professionOrOccupation')
      AND target_uri IS NULL AND label IS NOT NULL
    UNION ALL
    SELECT 'DDBEDM-06', sector, obj_id, 'ProvidedCHO', 'hasMet', target_uri
    FROM met WHERE value_kind IN ('dangling_id', 'ext_uri')
    UNION ALL
    SELECT 'DDBEDM-10', e.sector, e.obj_id, 'Event', '(no hasMet points here)', e.node_uri
    FROM events e
    ANTI JOIN met m ON m.sector = e.sector AND m.obj_id = e.obj_id AND m.target_uri = e.node_uri
    UNION ALL
    SELECT 'DDBEDM-14', sector, obj_id, 'ProvidedCHO',
           CASE WHEN agree THEN 'both paths, names agree' ELSE 'both paths, names conflict' END, names
    FROM both_paths
    UNION ALL
    SELECT 'DDBEDM-15', sector, obj_id, 'Agent', n_nodes || ' nodes, one name key', labels
    FROM dup_agents
    UNION ALL
    SELECT 'CORTEX-07', sector, obj_id, class, property, target_uri
    FROM st WHERE regexp_matches(target_uri, '^https?://d-nb\.info/gnd/?$')
    UNION ALL
    SELECT 'CORTEX-12', sector, obj_id, class, property, target_uri
    FROM st WHERE target_uri LIKE 'https://d-nb.info/gnd/_%'
),
layered AS (
    SELECT *,
        CASE WHEN defect IN ('CORTEX-03', 'CORTEX-05', 'CORTEX-08') THEN 1
             WHEN defect IN ('DDBEDM-04', 'DDBEDM-06', 'DDBEDM-10', 'DDBEDM-14') THEN 2
             ELSE 3 END AS layer,
        hash(obj_id || 'faust-poc-1') AS h
    FROM hits
),
one_per_record AS (
    SELECT * FROM layered
    QUALIFY row_number() OVER (PARTITION BY defect, obj_id ORDER BY property, value) = 1
),
spread AS (
    SELECT *, row_number() OVER (PARTITION BY defect, sector ORDER BY h) AS rank_in_sector
    FROM one_per_record
),
picked AS (
    SELECT * FROM spread
    QUALIFY row_number() OVER (PARTITION BY defect ORDER BY rank_in_sector, h) <= 3
),
n_faust AS (
    SELECT defect, count(DISTINCT obj_id) AS n_faust_records FROM hits GROUP BY ALL
),
titles AS (
    SELECT obj_id, min(label) AS title
    FROM st WHERE class = 'ProvidedCHO' AND property = 'title' AND label IS NOT NULL
    GROUP BY ALL
)
SELECT p.layer, p.defect, p.sector, p.obj_id, t.title,
       'https://www.deutsche-digitale-bibliothek.de/item/' || p.obj_id AS ddb_link,
       p.class, p.property, p.value, n.n_faust_records
FROM picked p JOIN n_faust n USING (defect) LEFT JOIN titles t USING (obj_id)
ORDER BY p.layer, p.defect, p.sector, p.obj_id
