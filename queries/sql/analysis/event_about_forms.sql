-- Event node abouts per sector by form: 32-character DDB ID, "#/..." pointer, http(s) URI, other;
-- with Event nodes (record, about), distinct abouts and the records they occur in.
-- Question (sprint-01 draft 08, gemea #12): which Event abouts take the record-scoped IRI
-- urn:ddbedm:<object-id>:<event-id> (cls-D53 amendment; only bare abouts are minted, D27)?
WITH ev AS (
    SELECT DISTINCT sector, obj_id, node_uri FROM statements WHERE class = 'Event'
)
SELECT
    sector,
    CASE
        WHEN regexp_matches(node_uri, '^[A-Z2-7]{32}$') THEN 'ddb_id'
        WHEN node_uri LIKE '#%'                         THEN 'hash_pointer'
        WHEN node_uri LIKE 'http%'                      THEN 'http'
        ELSE 'other'
    END AS about_form,
    count(*) AS event_nodes,
    count(DISTINCT node_uri) AS distinct_abouts,
    count(DISTINCT obj_id) AS records,
    min(node_uri) AS example_about,
    min(obj_id) AS example_obj_id
FROM ev
GROUP BY ALL
ORDER BY sector, about_form;
