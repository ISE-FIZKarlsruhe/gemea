-- part_whole_by_sector: part-whole statements per sector: does sector 5 Media
-- Library model parts at all? Context: Media Library CQ10-0034 (ArCo CQ33 "Which accessories belong to musical
-- instrument X?") rejected because s5 has no isPartOf modelling.
-- Property search over all 49 distinct statements.property names (checked 2026-12-02): no hasPart, dc:relation,
-- edm:isNextInSequence, CRM P46 or P106; names matching '%part%' are isPartOf and P11_had_participant (not part-whole,
-- left out). Counted here: isPartOf (ProvidedCHO, PhysicalThing, Agent) and, as hierarchy signals,
-- hierarchyType / hierarchyPosition. Agent.isPartOf links an institution to its parent organisation, not object parts.
-- One row per sector x class.property x value_kind x target class (all 7 sectors, plus a row with zero counts where a
-- sector has none of a property), with statements, records, records in the sector and share of records.
-- Run with --root data/analysis (or data/analysis_goethe_faust).
WITH
props(class, property, part_whole) AS (VALUES
    ('ProvidedCHO', 'isPartOf', 'object part-whole'),
    ('PhysicalThing', 'isPartOf', 'object part-whole'),
    ('ProvidedCHO', 'hierarchyType', 'hierarchy signal'),
    ('ProvidedCHO', 'hierarchyPosition', 'hierarchy signal'),
    ('Agent', 'isPartOf', 'organisation hierarchy (not object parts)')
),
hits AS (
    SELECT s.sector::INTEGER AS sector, s.class, s.property, s.value_kind, coalesce(s.target_class, '') AS target_class,
           count(*) AS n_statements, count(DISTINCT s.obj_id) AS n_records
    FROM statements s SEMI JOIN props p ON p.class = s.class AND p.property = s.property
    GROUP BY ALL
),
sizes AS (SELECT sector::INTEGER AS sector, count(*) AS n_records_sector FROM objects GROUP BY 1),
per_prop AS (
    SELECT s.sector, p.class, p.property, p.part_whole,
           count(DISTINCT st.obj_id) AS n_records_any
    FROM sizes s CROSS JOIN props p
    LEFT JOIN statements st ON st.sector::INTEGER = s.sector AND st.class = p.class AND st.property = p.property
    GROUP BY ALL
)
SELECT pp.sector, l.sector_label, pp.class || '.' || pp.property AS class_property, pp.part_whole,
       h.value_kind, h.target_class, coalesce(h.n_statements, 0) AS n_statements,
       coalesce(h.n_records, 0) AS n_records_kind, pp.n_records_any AS n_records_with_property, z.n_records_sector,
       round(100.0 * pp.n_records_any / z.n_records_sector, 2) AS pct_records_with_property
FROM per_prop pp
JOIN sizes z USING (sector)
LEFT JOIN hits h ON h.sector = pp.sector AND h.class = pp.class AND h.property = pp.property
LEFT JOIN sector_labels l ON l.sector = pp.sector
ORDER BY pp.sector, pp.part_whole, class_property, n_statements DESC
