-- hierarchy_types: every hierarchyType value per sector × class (ProvidedCHO = the record, PhysicalThing = an
-- ancestor node), with its value count and the number of records it occurs in. Shows which archival levels and
-- literal top-level types (`repository`, `Tektonik_collection`) the DDB data in GeMeA contains.
SELECT sector, class, label AS hierarchy_type,
       label LIKE 'htype_%' AS is_htype_code,
       count(*) AS n_values,
       count(DISTINCT obj_id) AS n_records
FROM statements
WHERE property = 'hierarchyType'
GROUP BY ALL
ORDER BY sector, class, n_values DESC
