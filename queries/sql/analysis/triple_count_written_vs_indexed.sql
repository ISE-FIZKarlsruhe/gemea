-- triple_count_written_vs_indexed: triples the 7-sector transform counted per graph (build 20260523, 27,526,560
-- objects; column b_20260525 of triple_count_gap_20261202.csv) against the quads in the QLever index per top-level
-- graph, for ESWC-s1-storyline (2026-12-15).
-- Run from the gemea folder (reads only the two CSVs).
-- Mapping: transform graph/ddbedm, graph/mocho, graph/prov = index top-level ddbedm, mocho, prov (1:1 by IRI).
-- Not 1:1: index graph/work and graph/lang-title have no transform count (written by later jobs, not the transform);
-- the transform "residual" (total - 3 graphs, 15,689 triples) has no index graph.
-- Caveats: the 20260523 transform run used --merge (stats only, logged ".nq: skipped (--skip-nq)"), so the written
-- counts come from the stats, and which N-Quads files the index loaded is not recorded here.
WITH w AS (
    SELECT replace(measure, 'graph/', '') AS graph, b_20260525::BIGINT AS written
    FROM read_csv_auto('data/processed/analysis/triple_count_gap_20261202.csv', all_varchar = true)
    WHERE sector = 'Total' AND measure NOT IN ('objects')
),
i AS (
    SELECT graph, n::BIGINT AS indexed
    FROM read_csv_auto('data/processed/analysis/named_graph_triples_index_20261203.csv', all_varchar = true)
    WHERE level = 'top' OR graph = 'ALL'
),
j AS (
    SELECT CASE WHEN w.graph = 'total' THEN 'ALL'
                WHEN w.graph LIKE 'residual%' THEN 'residual (total - 3 graphs)'
                ELSE w.graph END AS graph,
           w.written
    FROM w
)
SELECT coalesce(j.graph, i.graph) AS graph,
       CASE WHEN j.graph IS NOT NULL AND i.graph IS NOT NULL THEN '1:1'
            WHEN j.graph IS NULL THEN 'index only' ELSE 'transform only' END AS mapping,
       j.written, i.indexed,
       j.written - i.indexed AS written_minus_indexed,
       round(100.0 * i.indexed / j.written, 2) AS pct_indexed_of_written
FROM j FULL JOIN i ON i.graph = j.graph
ORDER BY CASE coalesce(j.graph, i.graph) WHEN 'ALL' THEN 2 ELSE 1 END, j.written DESC NULLS LAST;
