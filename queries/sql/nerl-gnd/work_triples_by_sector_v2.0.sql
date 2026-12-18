-- work_triples_by_sector_v2.0: triples in graph/work of the v2.0 Werk-link run 20261217T110820Z, by DDB sector.
-- Record triples (subject mocho/<obj_id>, its /performance and /performance/time-span) go to the record's sector,
-- from werk_input.parquet. Work triples (subject work/<gnd_id>: types and skos:exactMatch) go to the sector of
-- the records linking to that Work; a Work linked from records of more than one sector goes to the row 'several'.
-- Rows add up to the writer's graph/work count (200,732).
WITH lines AS (
    SELECT unnest(string_split(content, chr(10))) AS line
    FROM read_text('output/werk-linking/v2.0-20261216/gnd-work-links-20261217T110820Z.nq')
),
quads AS (
    SELECT
        regexp_extract(line, '^<https://gemea\.ise\.fiz-karlsruhe\.de/(mocho|work)/', 1) AS kind,
        regexp_extract(line, '^<https://gemea\.ise\.fiz-karlsruhe\.de/(mocho|work)/([^/>]+)', 2) AS subject_id,
        regexp_extract(line, ' <https://gemea\.ise\.fiz-karlsruhe\.de/work/([^>]+)> <[^>]+> \.$', 1) AS object_work
    FROM lines
    WHERE line LIKE '% <https://gemea.ise.fiz-karlsruhe.de/graph/work> .'
),
records AS (
    SELECT obj_id, sector
    FROM read_parquet('output/werk-linking/v2.0-20261216/werk_input.parquet')
),
work_sectors AS (
    SELECT q.object_work AS work_id, count(DISTINCT r.sector) AS n_sectors, min(r.sector) AS sector
    FROM quads q JOIN records r ON r.obj_id = q.subject_id
    WHERE q.kind = 'mocho' AND q.object_work <> ''
    GROUP BY q.object_work
),
attributed AS (
    SELECT CAST(r.sector AS VARCHAR) AS sector, 'record' AS triple_kind
    FROM quads q JOIN records r ON r.obj_id = q.subject_id
    WHERE q.kind = 'mocho'
    UNION ALL
    SELECT CASE WHEN w.n_sectors = 1 THEN CAST(w.sector AS VARCHAR) ELSE 'several' END, 'work'
    FROM quads q JOIN work_sectors w ON w.work_id = q.subject_id
    WHERE q.kind = 'work'
)
SELECT
    coalesce(sector, 'all') AS sector,
    count(*) FILTER (WHERE triple_kind = 'record') AS record_triples,
    count(*) FILTER (WHERE triple_kind = 'work') AS work_triples,
    count(*) AS triples
FROM attributed
GROUP BY ROLLUP (sector)
ORDER BY grouping(sector), sector;
