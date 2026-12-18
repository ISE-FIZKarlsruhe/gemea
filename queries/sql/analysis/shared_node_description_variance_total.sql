-- shared_node_description_variance_total: the per-class totals of shared_node_description_variance (nodes with an
-- http IRI) and shared_node_description_variance_bareid (bare IDs, urn:ddbedm:<id>), side by side and summed; an
-- upper bound on the pairs the graph/ddbedm first-wins rule can drop.
-- Run: duckdb -csv < queries/sql/analysis/shared_node_description_variance_total.sql > data/processed/analysis/shared_node_description_variance_total_20261218.csv
WITH a AS (SELECT 'http IRI' AS ids, * FROM read_csv_auto('data/processed/analysis/shared_node_description_variance_20261218.csv') WHERE property = '*'
           UNION ALL
           SELECT 'bare ID', * FROM read_csv_auto('data/processed/analysis/shared_node_description_variance_bareid_20261218.csv') WHERE property = '*')
SELECT * FROM (
SELECT class, ids, shared_nodes, varying_nodes, varying_pairs FROM a
UNION ALL
SELECT class, 'total', sum(shared_nodes), sum(varying_nodes), sum(varying_pairs) FROM a GROUP BY class
UNION ALL
SELECT 'all', 'total', sum(shared_nodes), sum(varying_nodes), sum(varying_pairs) FROM a
) ORDER BY class = 'all', class, ids;
