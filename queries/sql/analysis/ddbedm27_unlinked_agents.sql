-- ddbedm27_unlinked_agents: DDBEDM-27 unlinked Agents, the Agent counterpart of DDBEDM-10 unlinked Events
-- (ddb_issue_counts.sql). Run with --root data/analysis.
-- An unlinked Agent = an edm:Agent node (class Agent, node_uri) of a record such that
--   * no statement of the same record has target_uri = that node_uri under ProvidedCHO creator / contributor /
--     dcPublisher, Event P11_had_participant, or any Aggregation property, and
--   * the Agent itself has no wasPresentAt.
-- Second count, unlinked_any [added after the first run]: no statement of the record at all has target_uri = the
-- node_uri (other than the node's own statements), and no wasPresentAt. The first run showed two paths the list
-- above misses: Agent isPartOf -> Agent (provider organisation chains under the Aggregation's dataProvider; 8.0 M
-- references in Library alone) and ProvidedCHO dcSubject / dcTermSubject / dcTermsSubject -> Agent (persons as subject).
-- Agent nodes without any property besides about leave no statements and are not counted (as DDBEDM-10).
-- part = 'sector':          per sector (+ All): unlinked Agent nodes, records with at least one, records, %.
-- part = 'sector_major':    the same per sector x major mapping version (part before the first dot; '(none)').
-- part = 'wemi_example':    the three Museum records of view_fields_overlap_agent (d edm_none): unlinked nodes each.
-- example_obj_ids: 3 obj_ids with at least one unlinked Agent (lowest hash). sector grouped as text.
WITH agents AS MATERIALIZED (
    SELECT obj_id, node_uri, bool_or(property = 'wasPresentAt') AS has_was_present
    FROM statements WHERE class = 'Agent' AND node_uri IS NOT NULL
    GROUP BY obj_id, node_uri
),
refs AS MATERIALIZED (
    -- every statement of the record that points at one of its own Agent nodes (one pass; selective join)
    SELECT a.obj_id, a.node_uri,
           bool_or((s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor', 'dcPublisher'))
                   OR (s.class = 'Event' AND s.property = 'P11_had_participant')
                   OR s.class = 'Aggregation') AS listed_ref
    FROM statements s JOIN agents a ON a.obj_id = s.obj_id AND s.target_uri = a.node_uri
    WHERE s.target_uri IS NOT NULL AND s.node_uri IS DISTINCT FROM s.target_uri
    GROUP BY a.obj_id, a.node_uri
),
flagged AS (
    SELECT a.obj_id, NOT a.has_was_present AND NOT coalesce(r.listed_ref, false) AS is_unlinked,
           NOT a.has_was_present AND r.node_uri IS NULL AS is_unlinked_any
    FROM agents a LEFT JOIN refs r ON r.obj_id = a.obj_id AND r.node_uri = a.node_uri
),
unlinked AS (SELECT obj_id, count(*) AS n FROM flagged WHERE is_unlinked GROUP BY obj_id),
unlinked_any AS (SELECT obj_id, count(*) AS n FROM flagged WHERE is_unlinked_any GROUP BY obj_id),
recs AS (
    SELECT obj_id, sector::VARCHAR AS sector, coalesce(split_part(mapping_version, '.', 1), '(none)') AS major
    FROM objects
),
joined AS (
    SELECT r.*, u.n, ua.n AS n_any
    FROM recs r LEFT JOIN unlinked u USING (obj_id) LEFT JOIN unlinked_any ua USING (obj_id)
),
by_sector AS (
    SELECT 'sector' AS part, sector, NULL AS major,
           coalesce(sum(n), 0)::BIGINT AS unlinked_agent_nodes, count(n) AS records_affected, count(*) AS records,
           coalesce(sum(n_any), 0)::BIGINT AS unlinked_any_nodes, count(n_any) AS records_affected_any,
           list(obj_id ORDER BY hash(obj_id)) FILTER (WHERE n IS NOT NULL)[1:3] AS ex,
           list(obj_id ORDER BY hash(obj_id)) FILTER (WHERE n_any IS NOT NULL)[1:3] AS ex_any
    FROM joined GROUP BY GROUPING SETS ((sector), ())
),
by_major AS (
    SELECT 'sector_major' AS part, sector, major,
           coalesce(sum(n), 0)::BIGINT, count(n), count(*),
           coalesce(sum(n_any), 0)::BIGINT, count(n_any),
           list(obj_id ORDER BY hash(obj_id)) FILTER (WHERE n IS NOT NULL)[1:3],
           list(obj_id ORDER BY hash(obj_id)) FILTER (WHERE n_any IS NOT NULL)[1:3]
    FROM joined GROUP BY GROUPING SETS ((sector, major), (major))
),
wemi AS (
    SELECT 'wemi_example' AS part, j.sector, j.major, coalesce(j.n, 0)::BIGINT, (j.n IS NOT NULL)::INT, 1,
           coalesce(j.n_any, 0)::BIGINT, (j.n_any IS NOT NULL)::INT, [j.obj_id], [j.obj_id]
    FROM joined j
    WHERE j.obj_id IN ('HYKLS7O6W2IDX6GE6VTVDXBPNEY3H4NI', 'VUBMAJ4U2KHNTH7QV3S2NFS5RR6WDD6P',
                       'SKNHRRN2A23VS7SEEIX2TEJR7XNKLX7W')
),
allrows AS (SELECT * FROM by_sector UNION ALL SELECT * FROM by_major UNION ALL SELECT * FROM wemi)
SELECT part, a.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = a.sector), 'All') AS sector_label,
       major, unlinked_agent_nodes, records_affected, records,
       round(100.0 * records_affected / records, 2) AS pct_records,
       unlinked_any_nodes, records_affected_any, round(100.0 * records_affected_any / records, 2) AS pct_records_any,
       array_to_string(ex, ' ') AS example_obj_ids, array_to_string(ex_any, ' ') AS example_obj_ids_any
FROM allrows a
ORDER BY part DESC, a.sector::BIGINT NULLS FIRST, major;
