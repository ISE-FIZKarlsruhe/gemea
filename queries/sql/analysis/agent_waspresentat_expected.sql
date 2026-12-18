-- For Goethe (GND 118540238, http and https) and Schiller (GND 118607626): the records whose Agent
-- node for them states wasPresentAt, the statements, and the distinct (record, event) pairs, which is the number of
-- edm:wasPresentAt links graph/ddbedm holds if no record's description of the agent is dropped (events are minted
-- per record, urn:ddbedm:<obj_id>:<event-id>).
-- Run: .venv/bin/python scripts/analysis/run_queries.py --only agent_waspresentat_expected
SELECT node_uri,
       count(DISTINCT obj_id) AS records,
       count(*) AS statements,
       count(DISTINCT obj_id || ' ' || target_uri) AS record_event_pairs
FROM statements
WHERE class = 'Agent' AND property = 'wasPresentAt'
  AND node_uri IN ('http://d-nb.info/gnd/118540238', 'https://d-nb.info/gnd/118540238',
                   'http://d-nb.info/gnd/118607626', 'https://d-nb.info/gnd/118607626')
GROUP BY node_uri ORDER BY node_uri;
