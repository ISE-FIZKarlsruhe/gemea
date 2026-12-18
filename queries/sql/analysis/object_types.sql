-- object_types: objects per sector × mediatype × edm:type × dc:type.
-- An object with several dc:type values counts once per value; n_objects_total is per sector.
WITH dctype AS (
    SELECT obj_id, label AS dc_type
    FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'dcType'
)
SELECT o.sector, s.sector_label, o.mediatype, m.mediatype_label, o.edm_type,
       coalesce(d.dc_type, '(none)') AS dc_type,
       count(DISTINCT o.obj_id) AS n_objects
FROM objects o
LEFT JOIN dctype d USING (obj_id)
LEFT JOIN sector_labels s ON s.sector = o.sector
LEFT JOIN mediatype_labels m ON m.mediatype = o.mediatype
GROUP BY ALL
ORDER BY o.sector, n_objects DESC
