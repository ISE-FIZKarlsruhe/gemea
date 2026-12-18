-- types_authority_by_sector: which vocabulary the URI-valued type fields of a ProvidedCHO link to, per sector, for the
-- public Types page chart "Type fields linked to an authority" (docs/02-types.md §4: one bar per source).
-- Fields: ProvidedCHO dcType (dc:type) and ProvidedCHO hasType (edm:hasType). A value is a URI when its value_kind is
-- node_ext or ext_uri (the rule of type_signals_by_sector n_uri; hastype_by_sector counts node_ext only, and the
-- uri_bases part shows the value_kind of every base, so the two can be compared).
-- Source of a URI value, first rule that fits:
--   gnd         target_ns gnd (d-nb.info/gnd/)
--   aat         target_ns aat, a vocab.getty.edu/page/aat/ URI, or one of the two German AAT copies
--               aat.vocnet.org/de/ and www.aat-deutsch.de/aat/ (counted as aat)
--   tgn         target_ns tgn, or a vocab.getty.edu/page/tgn/ URI
--   wd          target_ns wd, or a wikidata.org/wiki/Q URI
--   vocnet      a ddb.vocnet.org URI (the DDB's own vocabularies, e.g. hierarchietyp; not an external authority)
--   filmportal  a filmportal.vocnet.org URI (filmportal.de's vocabulary, hosted on vocnet)
--   other       any other URI; its bases are listed in the uri_bases part
-- Output, two parts (column part):
--   shares     one row per sector (1-7 with the preferred label from sector_labels, plus All) x field x source:
--              n_records_source  records with at least one value of the field from that source
--              n_records         all records of the sector; pct = 100 * n_records_source / n_records
--              Two summary sources per field: any (at least one URI of any source) and any_non_vocnet (at least one
--              URI not from vocnet). A record with URIs from two sources counts under both, so the source rows of a
--              field can add up to more than its any row.
--   uri_bases  one row per field x source x value_kind x uri_base, over the whole corpus: n_values, n_records,
--              n_bare (values whose URI is the bare base with no identifier, e.g. http://d-nb.info/gnd/).
--              sector columns are NULL here.
-- Run with --root data/analysis (and data/analysis_goethe_faust with --out-dir data/processed/analysis_goethe_faust).
WITH
recs AS (
    SELECT sector::VARCHAR AS sector, obj_id FROM objects
),
size AS (
    SELECT coalesce(sector, 'All') AS sector, count(*) AS n_records FROM recs GROUP BY GROUPING SETS ((sector), ())
),
vals AS MATERIALIZED (
    SELECT sector::VARCHAR AS sector, obj_id, property AS field, value_kind, target_uri, uri_base,
           CASE WHEN target_ns = 'gnd' THEN 'gnd'
                WHEN target_ns = 'aat' OR target_uri ILIKE '%vocab.getty.edu/page/aat/%'
                     OR target_uri ILIKE '%://aat.vocnet.org/de/%' OR target_uri ILIKE '%://www.aat-deutsch.de/aat/%' THEN 'aat'
                WHEN target_ns = 'tgn' OR target_uri ILIKE '%vocab.getty.edu/page/tgn/%' THEN 'tgn'
                WHEN target_ns = 'wd' OR target_uri ILIKE '%wikidata.org/wiki/Q%' THEN 'wd'
                WHEN target_uri ILIKE '%://ddb.vocnet.org/%' THEN 'vocnet'
                WHEN target_uri ILIKE '%://filmportal.vocnet.org/%' THEN 'filmportal'
                ELSE 'other' END AS source
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('dcType', 'hasType') AND value_kind IN ('node_ext', 'ext_uri')
),
rec_sources AS (
    SELECT DISTINCT sector, obj_id, field, source FROM vals
    UNION ALL
    SELECT DISTINCT sector, obj_id, field, 'any' FROM vals
    UNION ALL
    SELECT DISTINCT sector, obj_id, field, 'any_non_vocnet' FROM vals WHERE source <> 'vocnet'
),
counts AS (
    SELECT coalesce(sector, 'All') AS sector, field, source, count(*) AS n_records_source
    FROM rec_sources GROUP BY GROUPING SETS ((sector, field, source), (field, source))
),
grid AS (
    SELECT z.sector, z.n_records, f.field, s.source, s.source_order
    FROM size z
    CROSS JOIN (VALUES ('dcType'), ('hasType')) AS f(field)
    CROSS JOIN (VALUES (1, 'gnd'), (2, 'aat'), (3, 'tgn'), (4, 'wd'), (5, 'vocnet'), (6, 'filmportal'), (7, 'other'),
                       (8, 'any'), (9, 'any_non_vocnet')) AS s(source_order, source)
),
shares AS (
    SELECT 'shares' AS part, g.sector, CASE g.sector WHEN 'All' THEN 'All' ELSE l.sector_label END AS sector_label, g.field, g.source, NULL::VARCHAR AS value_kind,
           NULL::VARCHAR AS uri_base, coalesce(c.n_records_source, 0) AS n_records_source, g.n_records,
           round(100.0 * coalesce(c.n_records_source, 0) / g.n_records, 2) AS pct,
           NULL::BIGINT AS n_values, NULL::BIGINT AS n_bare,
           CASE g.sector WHEN 'All' THEN 8 ELSE try_cast(g.sector AS INTEGER) END AS sector_order, g.source_order
    FROM grid g
    LEFT JOIN counts c ON c.sector = g.sector AND c.field = g.field AND c.source = g.source
    LEFT JOIN sector_labels l ON g.sector <> 'All' AND l.sector = try_cast(g.sector AS INTEGER)
),
bases AS (
    SELECT 'uri_bases' AS part, NULL::VARCHAR AS sector, NULL::VARCHAR AS sector_label, field, source, value_kind,
           uri_base, count(DISTINCT obj_id) AS n_records_source, NULL::BIGINT AS n_records, NULL::DOUBLE AS pct,
           count(*) AS n_values, count(*) FILTER (WHERE target_uri = uri_base) AS n_bare,
           9 AS sector_order, 0 AS source_order
    FROM vals GROUP BY field, source, value_kind, uri_base
)
SELECT part, sector, sector_label, field, source, value_kind, uri_base, n_records_source, n_records, pct, n_values,
       n_bare
FROM (SELECT * FROM shares UNION ALL SELECT * FROM bases)
ORDER BY sector_order, field, source_order, source, n_values DESC NULLS FIRST, uri_base
