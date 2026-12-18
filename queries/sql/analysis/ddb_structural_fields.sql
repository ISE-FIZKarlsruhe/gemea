-- ddb_structural_fields: statements with property hierarchyPosition or aggregationEntity, per sector x class (+ All),
-- for GeMeA drafts 01 + 03 (gemea #5, #7; GEMEA sprint-01 quality specs, 2026-12-16): expected number of lines whose
-- predicate moves to the .../edm/ namespace in graph/ddbedm.
-- Run with --root data/analysis (or data/analysis_goethe_faust).
-- n_values = statement rows (one per non-empty value); n_records = distinct obj_id; property_iri as extracted.
-- All rows: per property over all sectors and classes, and per property x class over all sectors.
SELECT s.property,
       s.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = s.sector), 'All') AS sector_label,
       coalesce(s.class, 'All') AS class,
       s.property_iri,
       count(*) AS n_values,
       count(DISTINCT s.obj_id) AS n_records
FROM (SELECT sector::VARCHAR AS sector, class, property, property_iri, obj_id
      FROM statements WHERE property IN ('hierarchyPosition', 'aggregationEntity')) s
GROUP BY GROUPING SETS ((s.property, s.property_iri, s.sector, s.class), (s.property, s.property_iri, s.class),
                        (s.property, s.property_iri))
ORDER BY s.property, s.sector NULLS FIRST, class;
