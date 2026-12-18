-- Triples per named graph in the full transform (all seven sectors), from the transform's
-- per-sector triple counts (output/mocho-transform-triples.csv, written 2026-05-07 by the
-- transform stats run; output/ is gitignored, so this query keeps the numbers citable).
-- graph/work (Werk linking) is not in that file; graph/lang-title is not counted there either.
-- Caveat: the object count (26,846,614) differs from the 27.5M in the KG; see TD-046.
WITH t AS (
    SELECT *
    FROM read_csv_auto('output/mocho-transform-triples.csv', header = true)
    WHERE sector = 'Total'
)
SELECT named_graph, triples, objects FROM (
    SELECT 1 AS ord, 'graph/ddbedm' AS named_graph, ddbedm_triples AS triples, objects FROM t
    UNION ALL
    SELECT 2, 'graph/mocho', mocho_triples, objects FROM t
    UNION ALL
    SELECT 3, 'graph/prov', prov_triples, objects FROM t
    UNION ALL
    SELECT 4, 'total (ddbedm + mocho + prov)', total_triples, objects FROM t
)
ORDER BY ord;
