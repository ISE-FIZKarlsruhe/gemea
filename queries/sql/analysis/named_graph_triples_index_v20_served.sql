-- named_graph_triples_index_v20_served: triples per named graph served by the live GEMEA v2.0 endpoint after both patches
-- (mocho:hasCreator and the Flair Werk links), against the triples written (v2.0 transform + patches).
--         Input: data/processed/analysis/named_graph_triples_index_v2.0_20261217-werk.tsv (graph, n; gitignored; ALL = COUNT over all graphs).
--         The two Werk run graphs were not in that block; their served counts are the load's after-counts
--: rule-span 186,659, model-span 19,404.
-- Written: data/processed/release/transform_v2.0_stats_by_graph_20261216.csv (seven s<n>-stats.json), plus
--         prov-shared.nq 50,531,502, mocho-hascreator-20261217.nq 561,911 (graph/mocho),
--         gnd-work-links-20261217.nq (graph/work 200,732; rule-span 186,659; model-span 19,404) and
--         gnd-work-links-prov-20261217.nq 161 (graph/prov).
-- The run graphs repeat graph/work triples, so they are left out of sum_top_level, as ALL counts distinct triples.
-- Output: one row per graph (level top or run), then sum_top_level (written incl. patches vs served), ALL,
--         all_minus_sum_top_level (> 0 = triples in graphs not counted, here the two ontology graphs: graph/ontology/mocho 39,606 and graph/ontology/ddbedm 755,
--         together 40,284 distinct triples, 162 of them also in a data graph;
--         and stats_build_total (?cmd=stats, which ignores SPARQL-update additions).
-- Run from the gemea folder.
WITH
served_raw AS (
    SELECT graph, CAST(n AS BIGINT) AS n
    FROM read_csv('data/processed/analysis/named_graph_triples_index_v2.0_20261217-werk.tsv',
                  delim = '\t', header = true, columns = {'graph': 'VARCHAR', 'n': 'VARCHAR'})
),
served AS (
    SELECT graph, n FROM served_raw WHERE graph <> 'ALL'
    UNION ALL SELECT 'work/20261217T110820Z/rule-span', 186659
    UNION ALL SELECT 'work/20261217T110820Z/model-span', 19404
),
t AS (
    SELECT sum(ddbedm) AS ddbedm, sum(mocho) AS mocho, sum(prov) AS prov
    FROM read_csv_auto('data/processed/release/transform_v2.0_stats_by_graph_20261216.csv')
),
written(graph, transform, patches) AS (
    SELECT 'ddbedm', ddbedm, 0 FROM t
    UNION ALL SELECT 'mocho', mocho, 561911 FROM t
    UNION ALL SELECT 'prov', prov + 50531502, 161 FROM t
    UNION ALL SELECT 'work', 0, 200732
    UNION ALL SELECT 'work/20261217T110820Z/rule-span', 0, 186659
    UNION ALL SELECT 'work/20261217T110820Z/model-span', 0, 19404
),
rows AS (
    SELECT s.graph,
           CASE WHEN s.graph LIKE 'work/%' THEN 'run' ELSE 'top' END AS level,
           w.transform, w.patches, w.transform + w.patches AS written, s.n AS served
    FROM served s LEFT JOIN written w USING (graph)
),
n_all AS (SELECT n FROM served_raw WHERE graph = 'ALL'),
top AS (SELECT * FROM rows WHERE level = 'top')
SELECT row_number() OVER (ORDER BY level DESC, served DESC) AS rank,
       'https://gemea.ise.fiz-karlsruhe.de/graph/' || graph AS graph_iri, graph, level,
       transform::BIGINT AS written_transform, patches::BIGINT AS written_patches, written::BIGINT AS written,
       served, round(100.0 * served / written, 2) AS pct_served_of_written,
       round(100.0 * served / (SELECT n FROM n_all), 4) AS pct_of_all
FROM rows
UNION ALL
SELECT 90, NULL, 'sum_top_level', 'check', sum(transform)::BIGINT, sum(patches)::BIGINT, sum(written)::BIGINT, sum(served),
       round(100.0 * sum(served) / sum(written), 2), round(100.0 * sum(served) / (SELECT n FROM n_all), 4)
FROM top
UNION ALL
SELECT 91, NULL, 'ALL', 'check', NULL, NULL, NULL, n, NULL, 100.0 FROM n_all
UNION ALL
SELECT 92, NULL, 'all_minus_sum_top_level', 'check', NULL, NULL, NULL, (SELECT n FROM n_all) - sum(served), NULL, NULL FROM top
UNION ALL
SELECT 93, NULL, 'stats_build_total', 'check', NULL, NULL, NULL, 2031360268, NULL, NULL
ORDER BY rank;
