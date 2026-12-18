-- named_graph_triples_index: triples per named graph in the live GEMEA QLever index, read from the per-graph COUNT
-- run on the server (run 4, 2026-12-03).
-- Input: data/processed/analysis/named_graph_triples_index_v4_20261203.tsv (graph, n; gitignored raw output, ALL = COUNT over all graphs).
-- Output: one row per graph (level top = graph directly under /graph/, span = a Werk-linking path graph), then
-- sum_top_level (the five top-level graphs), ALL, and all_minus_sum_top_level (the check sum; negative = triples counted in two top-level graphs).
WITH raw AS (
    SELECT graph, CAST(n AS BIGINT) AS n
    FROM read_csv('data/processed/analysis/named_graph_triples_index_v4_20261203.tsv',
                  delim = '\t', header = true, columns = {'graph': 'VARCHAR', 'n': 'VARCHAR'})
),
total AS (SELECT n AS n_all FROM raw WHERE graph = 'ALL'),
graphs AS (
    SELECT graph,
           CASE WHEN graph LIKE 'work/%' THEN 'span' ELSE 'top' END AS level,
           n
    FROM raw
    WHERE graph <> 'ALL'
),
top_sum AS (SELECT sum(n) AS n_top FROM graphs WHERE level = 'top')
SELECT row_number() OVER (ORDER BY level DESC, n DESC) AS rank,
       'https://gemea.ise.fiz-karlsruhe.de/graph/' || graph AS graph_iri,
       graph, level, n,
       round(100.0 * n / n_all, 4) AS pct_of_all
FROM graphs, total
UNION ALL
SELECT 90, NULL, 'sum_top_level', 'check', n_top, round(100.0 * n_top / n_all, 4) FROM top_sum, total
UNION ALL
SELECT 91, NULL, 'ALL', 'check', n_all, 100.0 FROM total
UNION ALL
SELECT 92, NULL, 'all_minus_sum_top_level', 'check', n_all - n_top, NULL FROM top_sum, total
ORDER BY rank;
