-- quads_written_by_graph: N-Quads the v2.0 transform wrote per graph, summed over the 7 sectors, and graph/mocho
-- per graph/ddbedm quad. Written, not served: QLever drops duplicates (served graph/mocho: 644,103,454 per the
-- creator-patch reload notice, 2026-12-17). Input: data/processed/release/transform_v2.0_stats_by_graph_20261216.csv.
-- Run: duckdb -csv < queries/sql/analysis/quads_written_by_graph.sql > data/processed/analysis/quads_written_by_graph_20261218.csv
SELECT sum(ddbedm) AS ddbedm, sum(mocho) AS mocho, sum(prov) AS prov,
       round(sum(mocho) / sum(ddbedm), 3) AS mocho_per_ddbedm
FROM read_csv_auto('data/processed/release/transform_v2.0_stats_by_graph_20261216.csv');
