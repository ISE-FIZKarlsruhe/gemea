-- shared_node_description_variance_bareid: as shared_node_description_variance, but for nodes with a bare ID (no
-- http IRI), which the transform names urn:ddbedm:<id> without record scope (utils.py mint_bare_id), so a bare ID that
-- recurs across records is one shared node. Measures how often the DDB source describes a shared node differently in different records.
-- The graph/ddbedm emitter writes an Agent, Place, Concept or TimeSpan node once, from the first record that names its
-- IRI (scripts/transform/emitters.py, _DEDUP_ENTITY_TYPES); a property-value pair that some records state for the node
-- and others do not can be lost. Per class and property: shared nodes
-- (absolute IRI, named by 2+ records), nodes with at least one varying pair, and varying pairs (stated by fewer records
-- than name the node). An upper bound on the loss: a pair survives if a record stating it was first in its worker.
-- property = '*' rows are the per-class totals.
-- Run: .venv/bin/python scripts/analysis/run_queries.py --only shared_node_description_variance_bareid
WITH s AS (
    SELECT class, node_uri, obj_id, property,
           coalesce(target_uri, label) || coalesce('@' || lang, '') AS val
    FROM statements
    WHERE class IN ('Agent', 'Place', 'Concept', 'TimeSpan')
      AND node_uri IS NOT NULL AND node_uri NOT LIKE 'http%' AND node_uri NOT LIKE 'urn:%'
      AND coalesce(target_uri, label) IS NOT NULL
), node_recs AS (
    SELECT class, node_uri, count(DISTINCT obj_id) AS n_recs
    FROM s GROUP BY class, node_uri
    HAVING count(DISTINCT obj_id) > 1
), pairs AS (
    SELECT s.class, s.node_uri, s.property, s.val, count(DISTINCT s.obj_id) AS pair_recs, n.n_recs
    FROM s JOIN node_recs n USING (class, node_uri)
    GROUP BY s.class, s.node_uri, s.property, s.val, n.n_recs
), per_node_prop AS (
    SELECT class, node_uri, property, count(*) FILTER (WHERE pair_recs < n_recs) AS varying_pairs
    FROM pairs GROUP BY class, node_uri, property
)
SELECT * FROM (
SELECT class, property,
       count(DISTINCT node_uri) AS shared_nodes,
       count(DISTINCT node_uri) FILTER (WHERE varying_pairs > 0) AS varying_nodes,
       sum(varying_pairs) AS varying_pairs
FROM per_node_prop GROUP BY class, property
UNION ALL
SELECT class, '*',
       count(DISTINCT node_uri),
       count(DISTINCT node_uri) FILTER (WHERE varying_pairs > 0),
       sum(varying_pairs)
FROM per_node_prop GROUP BY class
) ORDER BY class, property = '*' DESC, varying_pairs DESC;
