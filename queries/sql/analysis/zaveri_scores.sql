-- zaveri_scores: Zaveri-shaped scores (Zaveri et al. 2016, Table 3, p. 75) for the defects whose metric is a ratio,
-- next to the record share used everywhere else.
--   CN2 extensional conciseness, DDBEDM-15 one agent several nodes; instances = Agent nodes with a non-empty name key
--     (i)  no. of unique objects / total no. of object representations
--          = distinct (record, name key) / Agent nodes
--     (ii) 1 - instances that violate the uniqueness rule / relevant instances
--          rule: one Agent node per name key per record; violating = the surplus nodes, k - 1 in a group of k
--; so (ii) = 1 - sum(k - 1) / N = (i) by construction. The nodes of all groups of
--          2 or more (n_values of goethe_faust_ddbedm_errors.sql) are reported in reads_as for comparison.
--   CN1 intensional conciseness = no. of unique properties of a dataset / total no. of properties in a target schema;
--     interpretation (to confirm): target schema = the distinct ProvidedCHO keys in use; unique = those keys minus
--     the redundant ones (keys equivalent to another key in use):
--     CORTEX-03 dcTermSubject typo: dcTermSubject redundant to dcTermsSubject (1 key, counted if in use)
--     DDBEDM-14 parallel paths: creator and contributor redundant to the event path hasMet -> Event ->
--       P11_had_participant (2 keys, counted if in use)
--     CN1 is one value per dataset, independent of how many records carry the redundant key.
-- Name key as in agent_path_checks.sql. Run with --root data/analysis or --root data/analysis_goethe_faust.
WITH agent_names AS (
    SELECT obj_id, node_uri, min(label) AS label
    FROM statements WHERE class = 'Agent' AND property = 'prefLabel' AND label IS NOT NULL
    GROUP BY ALL
),
agent_keys AS (
    SELECT obj_id, node_uri,
           array_to_string(list_sort(list_filter(
               string_split(regexp_replace(regexp_replace(lower(label), '\([^)]*\)', ' ', 'g'), '[^\p{L}\p{N}]+', ' ', 'g'), ' '), x -> x <> '')), ' ') AS k
    FROM agent_names
),
groups AS (
    SELECT obj_id, k, count(DISTINCT node_uri) AS n_nodes FROM agent_keys WHERE k <> '' GROUP BY ALL
),
cn2 AS (
    SELECT sum(n_nodes) AS agent_nodes,
           count(*) AS unique_objects,
           coalesce(sum(n_nodes - 1) FILTER (WHERE n_nodes > 1), 0) AS violating,
           coalesce(sum(n_nodes) FILTER (WHERE n_nodes > 1), 0) AS nodes_in_groups
    FROM groups
),
cho_keys AS (
    SELECT DISTINCT property FROM statements WHERE class = 'ProvidedCHO'
),
cn1 AS (
    SELECT count(*) AS keys_in_use,
           count(*) FILTER (WHERE property = 'dcTermSubject'
                            AND 'dcTermsSubject' IN (SELECT property FROM cho_keys)) AS redundant_03,
           count(*) FILTER (WHERE property IN ('creator', 'contributor')
                            AND 'hasMet' IN (SELECT property FROM cho_keys)) AS redundant_14
    FROM cho_keys
)
SELECT 'DDBEDM-15' AS defect, 'one agent several nodes' AS label, 'CN2 extensional conciseness (i)' AS metric,
       unique_objects AS numerator, agent_nodes AS denominator,
       round(unique_objects / agent_nodes::DOUBLE, 6) AS score,
       'distinct (record, name key) / Agent nodes' AS reads_as
FROM cn2
UNION ALL
SELECT 'DDBEDM-15', 'one agent several nodes', 'CN2 extensional conciseness (ii)',
       violating, agent_nodes, round(1 - violating / agent_nodes::DOUBLE, 6),
       '1 - surplus Agent nodes (k - 1 per group of k sharing a name key) / Agent nodes; equals (i); nodes in such groups: '
       || nodes_in_groups
FROM cn2
UNION ALL
SELECT 'CORTEX-03', 'dcTermSubject typo', 'CN1 intensional conciseness',
       keys_in_use - redundant_03, keys_in_use, round((keys_in_use - redundant_03) / keys_in_use::DOUBLE, 6),
       '(ProvidedCHO keys in use - redundant keys) / keys in use'
FROM cn1
UNION ALL
SELECT 'DDBEDM-14', 'parallel paths', 'CN1 intensional conciseness',
       keys_in_use - redundant_14, keys_in_use, round((keys_in_use - redundant_14) / keys_in_use::DOUBLE, 6),
       '(ProvidedCHO keys in use - redundant keys) / keys in use'
FROM cn1
