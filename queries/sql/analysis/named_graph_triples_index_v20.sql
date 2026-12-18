-- named_graph_triples_index_v20: triples per named graph in the live GEMEA v2.0 QLever index (/data/gemea/qlever-20261217),
-- against the triples the v2.0 transform wrote.
--        Input: data/processed/analysis/named_graph_triples_index_v2.0_20261217.tsv (graph, n; gitignored; ALL = COUNT over all graphs).
-- Written: data/processed/release/transform_v2.0_stats_by_graph_20261216.csv (triples.by_graph of the seven s<n>-stats.json),
--        plus prov-shared.nq in graph/prov and the mocho:hasCreator patch
-- in graph/mocho.
-- index_build_total: num-triples-normal of the index before the patch.
-- Output: one row per counted graph with written, index and index/written; then sum_counted, ALL,
--         all_minus_sum_counted (> 0 = triples in graphs not counted, e.g. the ontology graphs) and all_minus_build_total.
-- Run from the gemea folder.
WITH
idx AS (
    SELECT graph, CAST(n AS BIGINT) AS n
    FROM read_csv('data/processed/analysis/named_graph_triples_index_v2.0_20261217.tsv',
                  delim = '\t', header = true, columns = {'graph': 'VARCHAR', 'n': 'VARCHAR'})
),
w AS (
    SELECT sum(ddbedm) AS ddbedm, sum(mocho) AS mocho, sum(prov) AS prov
    FROM read_csv_auto('data/processed/release/transform_v2.0_stats_by_graph_20261216.csv')
),
written(graph, written) AS (
    SELECT 'ddbedm', ddbedm FROM w
    UNION ALL SELECT 'mocho', mocho + 561911 FROM w
    UNION ALL SELECT 'prov', prov + 50531502 FROM w
),
counted AS (
    SELECT i.graph, i.n, wr.written
    FROM idx i LEFT JOIN written wr USING (graph)
    WHERE i.graph <> 'ALL'
),
n_all AS (SELECT n FROM idx WHERE graph = 'ALL')
SELECT row_number() OVER (ORDER BY n DESC) AS rank,
       'https://gemea.ise.fiz-karlsruhe.de/graph/' || graph AS graph_iri,
       graph, written::BIGINT AS written, n AS indexed,
       (written - n)::BIGINT AS written_minus_indexed,
       round(100.0 * n / written, 2) AS pct_indexed_of_written,
       round(100.0 * n / (SELECT n FROM n_all), 4) AS pct_of_all
FROM counted
UNION ALL
SELECT 90, NULL, 'sum_counted', (SELECT sum(written) FROM written)::BIGINT, sum(n),
       ((SELECT sum(written) FROM written) - sum(n))::BIGINT,
       round(100.0 * sum(n) / (SELECT sum(written) FROM written), 2),
       round(100.0 * sum(n) / (SELECT n FROM n_all), 4)
FROM counted
UNION ALL
SELECT 91, NULL, 'ALL', NULL, n, NULL, NULL, 100.0 FROM n_all
UNION ALL
SELECT 92, NULL, 'all_minus_sum_counted', NULL, (SELECT n FROM n_all) - sum(n), NULL, NULL, NULL FROM counted
UNION ALL
SELECT 93, NULL, 'all_minus_build_total', NULL, n - 2031360268, NULL, NULL, NULL FROM n_all
ORDER BY rank;
