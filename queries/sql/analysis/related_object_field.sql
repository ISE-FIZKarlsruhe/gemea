-- related_object_field: the portal field "Verwandtes Objekt/Literatur" (view field flex_mus_neu_330), per sector:
-- records and values, and how many values are plain text and how many carry a link (<a href=…>).
-- Why this field: in the API records of two Faust examples (EG07, EG10) its values are the values of
-- dc:relation (edm.RDF.ProvidedCHO.relation). The sector dumps behind the Parquet hold NO `relation` key under
-- ProvidedCHO in any sector (property_inventory), so dc:relation itself cannot be counted here; this field is
-- a proxy and a lower bound: other view fields may also feed dc:relation (not checked).
-- value_form: 'link' = the value contains an HTML anchor, 'text' = no anchor (a citation or note).
WITH f AS (
    SELECT sector, obj_id, CASE WHEN value LIKE '%<a href=%' THEN 'link' ELSE 'text' END AS value_form
    FROM record_fields
    WHERE block = 'view' AND field_key = 'flex_mus_neu_330'
),
sector_records AS (SELECT sector, count(*) AS sector_records FROM objects GROUP BY sector)
SELECT f.sector,
       count(DISTINCT f.obj_id) AS records,
       round(count(DISTINCT f.obj_id) / any_value(sr.sector_records)::DOUBLE, 6) AS share_of_sector_records,
       count(*) AS field_values,
       count(*) FILTER (WHERE value_form = 'text') AS text_values,
       count(*) FILTER (WHERE value_form = 'link') AS link_values,
       count(DISTINCT f.obj_id) FILTER (WHERE value_form = 'text') AS records_with_text_value,
       any_value(sr.sector_records) AS sector_records
FROM f JOIN sector_records sr USING (sector)
GROUP BY f.sector ORDER BY f.sector;
