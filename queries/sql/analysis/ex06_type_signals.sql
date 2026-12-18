-- sector 4) for the dispatch question "can edm:hasType give a class where htype is missing?".
-- Part 1: the record's htype and mediatype plus every ProvidedCHO dcType, hasType and dcSubject value, with target and
-- the Concept node's prefLabel. Part 2: the same provider's records by hasType label, to see whether the value is a
-- record-specific note or a dataset-wide type. Run with --root data/analysis.
WITH
rec AS (
    SELECT obj_id, sector, mediatype, hierarchy_type, provider_id, source_record_type
    FROM objects WHERE obj_id = 'YUHB35CBB6X6EQECCN2MY2P3SG5XRSBK'
),
sig AS (
    SELECT 'record' AS part, s.property, s.value_kind, s.label, s.target_uri, NULL::BIGINT AS n_records
    FROM statements s JOIN rec USING (obj_id)
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('dcType', 'hasType', 'dcSubject')
),
prov AS (
    SELECT 'provider' AS part, 'hasType' AS property, NULL AS value_kind, s.label, NULL AS target_uri,
           count(DISTINCT s.obj_id) AS n_records
    FROM statements s JOIN objects o USING (obj_id)
    WHERE o.provider_id = (SELECT provider_id FROM rec) AND o.sector = (SELECT sector FROM rec)
      AND s.class = 'ProvidedCHO' AND s.property = 'hasType'
    GROUP BY s.label
)
SELECT (SELECT hierarchy_type FROM rec) AS htype, (SELECT mediatype FROM rec) AS mediatype,
       (SELECT source_record_type FROM rec) AS source_format, *
FROM (SELECT * FROM sig UNION ALL SELECT * FROM prov)
ORDER BY part DESC, property, n_records DESC NULLS LAST;
