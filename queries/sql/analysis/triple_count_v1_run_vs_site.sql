-- triple_count_v1_run_vs_site: triples per sector of the v1.0 transform run (version 20260523) as the run's own
-- s<n>-stats.json report them, against the site table used as the v1.0 count so far, and against v2.0.
-- run  = data/processed/release/transform_v1.0_run_totals_20260523.csv: the "stats: … (N records, M triples)" lines of the
--        20260523 run, transform-workflow.md l.194–307, extracted with
--        grep -n "stats: .*20260523/s[1-7]-stats.json" transform-workflow.md | sed -E 's/^([0-9]+):.*\/s([1-7])-stats\.json \(([0-9,]+) records, ([0-9,]+) triples\).*/\1;\2;\3;\4/' | tr -d ',' | tr ';' ','
--        prov 1,073,412; total 7,071,452) equals the line counts per graph of the archived s7.nq.
-- site = column b_20260525 of data/processed/analysis/triple_count_gap_20261202.csv (site/content/corpus/_index.md, ca7e3d1),
--        the "~3.15 bn" figure.
-- v2   = data/processed/release/transform_v2.0_stats_by_graph_20261216.csv, sector stats only (without prov-shared.nq).
-- Run from the gemea folder.
WITH
labels(sector, site_label) AS (
    VALUES (1, 'Archive'), (2, 'Library'), (3, 'Monument Preserv.'), (4, 'Research'), (5, 'Media Library'),
           (6, 'Museum'), (7, 'Others')
),
run AS (SELECT sector, records, triples FROM read_csv_auto('data/processed/release/transform_v1.0_run_totals_20260523.csv')),
site AS (
    SELECT l.sector, g.b_20260525 AS site_total
    FROM read_csv_auto('data/processed/analysis/triple_count_gap_20261202.csv') g
    JOIN labels l ON l.site_label = g.sector
    WHERE g.measure = 'total'
),
v2 AS (
    SELECT sector, ddbedm + mocho + prov AS v2_total
    FROM read_csv_auto('data/processed/release/transform_v2.0_stats_by_graph_20261216.csv')
),
rows AS (
    SELECT run.sector, run.records, run.triples AS v1_run, site.site_total AS v1_site, v2.v2_total AS v2_sectors
    FROM run JOIN site USING (sector) JOIN v2 USING (sector)
)
SELECT CAST(sector AS VARCHAR) AS sector, records::BIGINT AS records, v1_run::BIGINT AS v1_run, v1_site::BIGINT AS v1_site, (v1_site - v1_run)::BIGINT AS site_minus_run,
       round(100.0 * (v1_site - v1_run) / v1_run, 2) AS site_over_run_pct,
       v2_sectors::BIGINT AS v2_sectors, (v2_sectors - v1_run)::BIGINT AS v2_minus_run, round(100.0 * (v2_sectors - v1_run) / v1_run, 2) AS v2_vs_run_pct
FROM rows
UNION ALL
SELECT 'Total', sum(records)::BIGINT, sum(v1_run)::BIGINT, sum(v1_site)::BIGINT, (sum(v1_site) - sum(v1_run))::BIGINT,
       round(100.0 * (sum(v1_site) - sum(v1_run)) / sum(v1_run), 2),
       sum(v2_sectors)::BIGINT, (sum(v2_sectors) - sum(v1_run))::BIGINT, round(100.0 * (sum(v2_sectors) - sum(v1_run)) / sum(v1_run), 2)
FROM rows
ORDER BY sector;
