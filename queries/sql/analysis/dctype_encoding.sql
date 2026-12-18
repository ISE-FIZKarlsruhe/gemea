-- dctype_encoding: how dc:type values of the ProvidedCHO are encoded, per sector (URI vs. literal).
-- Redoes data/processed/dc_type_by_sector.csv (dc_type_analysis.py, parquet flag is_ext_uri) on the analysis layer:
-- value_kind comes from the cortex JSON itself, and URI values without a label are kept.
-- uri_values = node_ext + ext_uri (a resource URI, with or without a node in the record).
WITH v AS (
    SELECT sector, obj_id, value_kind, label
    FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'dcType'
),
per_sector AS (
    SELECT sector,
           count(*)                                             AS n_values,
           count(*) FILTER (WHERE value_kind = 'literal')       AS literal_values,
           count(*) FILTER (WHERE value_kind = 'node_ext')      AS node_ext_values,
           count(*) FILTER (WHERE value_kind = 'ext_uri')       AS ext_uri_values,
           count(*) FILTER (WHERE value_kind = 'node_int')      AS node_int_values,
           count(*) FILTER (WHERE value_kind = 'dangling_id')   AS dangling_values,
           count(DISTINCT label) FILTER (WHERE value_kind = 'literal') AS literal_distinct,
           count(DISTINCT obj_id)                               AS objects_with_dctype
    FROM v
    GROUP BY sector
),
objects_per_sector AS (
    SELECT sector, count(*) AS n_objects FROM objects GROUP BY sector
)
SELECT p.sector, s.sector_label,
       p.n_values, p.literal_values, p.node_ext_values, p.ext_uri_values, p.node_int_values, p.dangling_values,
       p.node_ext_values + p.ext_uri_values                                        AS uri_values,
       round(100.0 * (p.node_ext_values + p.ext_uri_values) / p.n_values, 1)       AS uri_share_pct,
       p.literal_distinct, p.objects_with_dctype, o.n_objects,
       round(100.0 * p.objects_with_dctype / o.n_objects, 1)                       AS objects_with_dctype_pct
FROM per_sector p
JOIN objects_per_sector o USING (sector)
LEFT JOIN sector_labels s ON s.sector = p.sector
ORDER BY p.sector
