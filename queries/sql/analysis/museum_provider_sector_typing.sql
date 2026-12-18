-- museum_provider_sector_typing: where the museum sector (sparte006) is attached to agents in the DDB source, sector 6.
-- graph/ddbedm v2.0 types 53 nodes rdf:type sparte006 while 2,117,728 records are museum; this lists
-- every Agent node of sector-6 records with type sparte006, with the records that carry the type (records), all sector-6
-- records of the provider(s) behind it (provider_records), and the provider ids, so the
-- 53 can be compared with the source.
-- Run: .venv/bin/python scripts/analysis/run_queries.py --only museum_provider_sector_typing
WITH typed AS (
    SELECT node_uri, obj_id
    FROM statements
    WHERE sector = 6 AND class = 'Agent' AND property = 'type' AND target_uri LIKE '%sparte/sparte006'
), labels AS (
    SELECT node_uri, min(label) AS agent_label
    FROM statements
    WHERE sector = 6 AND class = 'Agent' AND property IN ('prefLabel', 'name') AND label IS NOT NULL
      AND node_uri IN (SELECT node_uri FROM typed)
    GROUP BY node_uri
)
SELECT t.node_uri, l.agent_label,
       count(DISTINCT t.obj_id) AS records,
       (SELECT count(*) FROM objects o2 WHERE o2.sector = 6
          AND o2.provider_id IN (SELECT o3.provider_id FROM typed t3 JOIN objects o3 USING (obj_id) WHERE t3.node_uri = t.node_uri)) AS provider_records,
       count(DISTINCT o.provider_id) AS providers,
       string_agg(DISTINCT o.provider_id, '; ' ORDER BY o.provider_id) AS provider_ids
FROM typed t
LEFT JOIN labels l USING (node_uri)
LEFT JOIN objects o USING (obj_id)
GROUP BY t.node_uri, l.agent_label
ORDER BY records DESC;
