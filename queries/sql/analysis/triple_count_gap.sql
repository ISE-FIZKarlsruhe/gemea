-- triple_count_gap: where the gap between two GEMEA v1.0 triple totals comes from (2026-12-02).
-- A = transform stats run of 2026-05-07 (output/mocho-transform-triples.csv; 26,846,614 objects; 3,043,413,783 triples).
-- B = the "post-submission, after pipeline fixes" table of 2026-05-25 (27,526,560 objects; 3,149,985,845 triples),
--     the source of "~3.15 bn" in earlier talks. Its 27,526,560 objects equal the record count of the analysis Parquet.
-- Both tables count the triples the transform wrote per graph (ddbedm, mocho, prov); neither has graph/work or
-- graph/lang-title as a column.
-- One row per sector x graph (plus 'objects' and 'total' and 'residual' = total minus the three graphs), with A, B,
-- B - A and its share of the total gap. Run from the gemea folder.
WITH
b_lines AS (
    SELECT trim(unnest(string_split(content, chr(10)))) AS line
    FROM read_text('site/content/corpus/_index.md')
),
b_cells AS (
    SELECT list_transform(string_split(trim(line, '|'), '|'), x -> trim(replace(replace(x, '*', ''), ',', ''))) AS c
    FROM b_lines
    WHERE line LIKE '|%' AND regexp_matches(line, '\|\s*\**[0-9][0-9,]{6,}')
),
b AS (
    SELECT c[1] AS sector, c[2]::BIGINT AS objects, c[3]::BIGINT AS total, c[4]::BIGINT AS ddbedm,
           c[5]::BIGINT AS mocho, c[6]::BIGINT AS prov
    FROM b_cells
),
a AS (
    SELECT sector, objects, total_triples AS total, ddbedm_triples AS ddbedm, mocho_triples AS mocho,
           prov_triples AS prov
    FROM read_csv_auto('output/mocho-transform-triples.csv', header = true)
),
long AS (
    SELECT 'A' AS src, sector, m.k AS measure, m.v AS n
    FROM a, LATERAL (VALUES ('objects', objects), ('graph/ddbedm', ddbedm), ('graph/mocho', mocho),
                            ('graph/prov', prov), ('total', total),
                            ('residual (total - 3 graphs)', total - ddbedm - mocho - prov)) m(k, v)
    UNION ALL
    SELECT 'B', sector, m.k, m.v
    FROM b, LATERAL (VALUES ('objects', objects), ('graph/ddbedm', ddbedm), ('graph/mocho', mocho),
                            ('graph/prov', prov), ('total', total),
                            ('residual (total - 3 graphs)', total - ddbedm - mocho - prov)) m(k, v)
),
wide AS (
    SELECT sector, measure,
           max(n) FILTER (WHERE src = 'A') AS a_20260507,
           max(n) FILTER (WHERE src = 'B') AS b_20260525
    FROM long
    GROUP BY sector, measure
),
gap AS (
    SELECT sector, b_20260525 - a_20260507 AS total_gap FROM wide WHERE measure = 'total'
)
SELECT w.sector, w.measure, w.a_20260507, w.b_20260525, w.b_20260525 - w.a_20260507 AS b_minus_a,
       CASE WHEN w.measure LIKE 'graph/%' OR w.measure LIKE 'residual%'
            THEN round(100.0 * (w.b_20260525 - w.a_20260507) / g.total_gap, 2) END AS pct_of_total_gap,
       round(100.0 * (w.b_20260525 - w.a_20260507) / nullif(w.a_20260507, 0), 2) AS pct_growth
FROM wide w JOIN gap g USING (sector)
ORDER BY w.sector = 'Total' DESC, w.sector,
         list_position(['objects', 'graph/ddbedm', 'graph/mocho', 'graph/prov', 'residual (total - 3 graphs)', 'total'],
                       w.measure)
