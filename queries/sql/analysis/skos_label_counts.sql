-- skos_label_counts: skos:altLabel vs skos:prefLabel values in DDB-EDM (the cortex edm.RDF block), per sector and
-- contextual class, to decide whether mocho needs skos:altLabel for variant names.
-- Run with --root data/analysis.
-- extract_statements.py writes one row per non-empty property value of every edm.RDF node, with no property filter,
-- so a property missing here is missing from the cortex DDB-EDM JSON, not dropped at extraction.
-- The class x property grid comes from all classes in the data, so altLabel rows show 0 where it never occurs.
-- entity_type: Agent, Place, TimeSpan, Concept, other (every other class). n_entities = distinct node_uri.
-- Output: one row per sector (plus all sectors, sector NULL) x entity_type x label property.
WITH lab AS (
    SELECT sector, obj_id, node_uri, property,
           CASE WHEN class IN ('Agent', 'Place', 'TimeSpan', 'Concept') THEN class ELSE 'other' END AS entity_type
    FROM statements
    WHERE property IN ('prefLabel', 'altLabel')
),
grid AS (
    SELECT s.sector, t.entity_type, p.property
    FROM (SELECT DISTINCT sector FROM objects) s,
         (VALUES ('Agent'), ('Place'), ('TimeSpan'), ('Concept'), ('other')) t(entity_type),
         (VALUES ('prefLabel'), ('altLabel')) p(property)
),
agg AS (
    SELECT sector, entity_type, property,
           count(*) AS n_values, count(DISTINCT node_uri) AS n_entities, count(DISTINCT obj_id) AS n_records
    FROM lab GROUP BY GROUPING SETS ((sector, entity_type, property), (entity_type, property))
),
full_grid AS (
    SELECT sector, entity_type, property FROM grid
    UNION ALL SELECT DISTINCT NULL, entity_type, property FROM grid
)
SELECT g.sector, coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector = g.sector), 'All') AS sector_label,
       g.entity_type, 'skos:' || g.property AS label_property,
       coalesce(a.n_values, 0) AS n_values, coalesce(a.n_entities, 0) AS n_entities, coalesce(a.n_records, 0) AS n_records
FROM full_grid g
LEFT JOIN agg a ON a.sector IS NOT DISTINCT FROM g.sector AND a.entity_type = g.entity_type AND a.property = g.property
ORDER BY g.sector NULLS LAST, g.entity_type, g.property DESC;
