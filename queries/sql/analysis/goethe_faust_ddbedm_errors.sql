-- goethe_faust_ddbedm_errors: records and values affected by each countable DDB-EDM structural defect
-- in the Goethe-Faust subset; one row per
-- defect, 0-hit defects included. Run with --root data/analysis_goethe_faust: the root is the subset, so no
-- id-list filter. Denominator n_records = all objects of the root. example_obj = smallest affected obj_id.
-- Companion of the CORTEX-NN value-defect query for the same subset (same columns).
--   DDBEDM-04 literal-only agent context  Agent placeOfBirth / placeOfDeath / professionOrOccupation value
--             with no target URI, only a literal (rule of faust_quality_samples.sql)
--   DDBEDM-06 hasMet event tokens         CHO hasMet value with no node in the record (value_kind dangling_id
--             or ext_uri; rule of ddb_issue_counts.sql)
--   DDBEDM-10 unlinked Events             Event node that no hasMet of the record points to (ddb_issue_counts.sql);
--             n_values = Events
--   DDBEDM-14 parallel paths              record names agents on both the shortcut (CHO creator / contributor)
--             and the event path (hasMet -> Event -> P11_had_participant -> Agent) and the two share no agent
--             name key ("both_conflict" of agent_path_checks.sql); records where the paths agree are harmless
--             (inventory) and not counted; n_values = distinct shortcut name keys in those records
--   DDBEDM-15 one agent several nodes     two or more Agent nodes of one record share a name key
--             (agent_path_checks.sql); n_values = Agent nodes in such groups
--   DDBEDM-16 location ID without node    CHO currentLocation value that is a non-URI id with no node in the
--             record (value_kind dangling_id)  [rule new in this query]
--   DDBEDM-17 time-span link without node Event occuredAt / occurredAt value whose target is not an edm:TimeSpan
--             node of the record (target_class not TimeSpan: dangling id, external URI, or another class);
--             counted per link, whereas dangling_timespan_links.sql counts an event only if none of its links
--             resolves  [rule new in this query]
-- Name key: parenthesised parts (roles, life dates) dropped, lower-case letter/digit tokens sorted; not GND
-- identity (a proposal to check, 2026-11-28).
-- Not counted: DDBEDM-02 string-typed links (inventory: probably not a defect; its unresolved part is
-- DDBEDM-17), DDBEDM-19 dc:relation as text (no relation key under ProvidedCHO in the data; the inventory's
-- portal-field proxy is not a DDB-EDM count), DDBEDM-23 building history missing in EDM (needs the portal
-- vs. EDM event comparison of compare_event_type_view.py, DenkXweb records of sector 3 only).
WITH met AS (
    SELECT obj_id, target_uri, value_kind FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'hasMet' AND target_uri IS NOT NULL
),
events AS (
    SELECT DISTINCT obj_id, node_uri FROM statements WHERE class = 'Event' AND node_uri IS NOT NULL
),
agent_names AS (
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
path_names AS (
    SELECT s.obj_id, 's' AS path, coalesce(a.label, s.label) AS nm
    FROM statements s LEFT JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')
    UNION ALL
    SELECT s.obj_id, 'c', a.label
    FROM statements s JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'Event' AND s.property = 'P11_had_participant'
),
path_keys AS (
    SELECT DISTINCT obj_id, path,
           array_to_string(list_sort(list_filter(
               string_split(regexp_replace(regexp_replace(lower(nm), '\([^)]*\)', ' ', 'g'), '[^\p{L}\p{N}]+', ' ', 'g'), ' '), x -> x <> '')), ' ') AS k
    FROM path_names WHERE nm IS NOT NULL
),
path_rec AS (
    SELECT obj_id,
           count(DISTINCT k) FILTER (path = 's') AS n_s,
           count(DISTINCT k) FILTER (path = 'c') AS n_c,
           count(*) FILTER (path = 's' AND k IN (SELECT c.k FROM path_keys c WHERE c.obj_id = p.obj_id AND c.path = 'c')) AS n_shared
    FROM path_keys p GROUP BY obj_id
),
dup_agents AS (
    SELECT obj_id, k, count(DISTINCT node_uri) AS n_nodes
    FROM agent_keys WHERE k <> ''
    GROUP BY ALL HAVING count(DISTINCT node_uri) > 1
),
hits AS (
    SELECT 'DDBEDM-04' AS defect, obj_id, count(*) AS n FROM statements
    WHERE class = 'Agent' AND property IN ('placeOfBirth', 'placeOfDeath', 'professionOrOccupation')
      AND target_uri IS NULL AND label IS NOT NULL
    GROUP BY ALL
    UNION ALL
    SELECT 'DDBEDM-06', obj_id, count(*) FROM met WHERE value_kind IN ('dangling_id', 'ext_uri') GROUP BY ALL
    UNION ALL
    SELECT 'DDBEDM-10', e.obj_id, count(*) FROM events e
    ANTI JOIN met m ON m.obj_id = e.obj_id AND m.target_uri = e.node_uri
    GROUP BY ALL
    UNION ALL
    SELECT 'DDBEDM-14', obj_id, n_s FROM path_rec WHERE n_s > 0 AND n_c > 0 AND n_shared = 0
    UNION ALL
    SELECT 'DDBEDM-15', obj_id, sum(n_nodes) FROM dup_agents GROUP BY ALL
    UNION ALL
    SELECT 'DDBEDM-16', obj_id, count(*) FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'currentLocation' AND value_kind = 'dangling_id'
    GROUP BY ALL
    UNION ALL
    SELECT 'DDBEDM-17', obj_id, count(*) FROM statements
    WHERE class = 'Event' AND property IN ('occuredAt', 'occurredAt') AND target_uri IS NOT NULL
      AND target_class IS DISTINCT FROM 'TimeSpan'
    GROUP BY ALL
),
defects AS (
    SELECT * FROM (VALUES
        ('DDBEDM-04', 'literal-only agent context'),
        ('DDBEDM-06', 'hasMet event tokens'),
        ('DDBEDM-10', 'unlinked Events'),
        ('DDBEDM-14', 'parallel paths'),
        ('DDBEDM-15', 'one agent several nodes'),
        ('DDBEDM-16', 'location ID without node'),
        ('DDBEDM-17', 'time-span link without node')
    ) AS d(defect, label)
),
total AS (SELECT count(*) AS n_records FROM objects)
SELECT d.defect, d.label,
       count(h.obj_id) AS n_records_affected,
       t.n_records,
       round(100.0 * count(h.obj_id) / t.n_records, 2) AS pct_records,
       coalesce(sum(h.n), 0) AS n_values,
       min(h.obj_id) AS example_obj
FROM defects d CROSS JOIN total t
LEFT JOIN hits h USING (defect)
GROUP BY d.defect, d.label, t.n_records
ORDER BY n_records_affected DESC, d.defect
