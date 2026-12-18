-- dctype_werk: how many records per sector have the dc:type value "Werk" (exact, case-insensitive, trimmed), next to
-- records whose dc:type only contains "werk" (Kunstwerk, Bauwerk, Werkzeug ...) and all records with a dc:type.
-- Question from mocho cls-D46 (EG07 Paralipomena autograph has dc:type "Werk", no htype). Also the number of data
-- providers and one example obj_id for the exact value. 2026-12-08.
WITH t AS (
  SELECT sector, obj_id, lower(trim(label)) AS l FROM statements
  WHERE class = 'ProvidedCHO' AND property = 'dcType' AND label IS NOT NULL
), prov AS (
  SELECT DISTINCT obj_id, label AS provider FROM statements WHERE class = 'Aggregation' AND property = 'dataProvider'
)
SELECT t.sector, s.sector_label,
       count(DISTINCT t.obj_id) FILTER (WHERE l = 'werk') AS records_dctype_werk,
       count(DISTINCT t.obj_id) FILTER (WHERE l <> 'werk' AND l LIKE '%werk%') AS records_dctype_contains_werk,
       count(DISTINCT t.obj_id) AS records_with_dctype,
       round(100.0 * count(DISTINCT t.obj_id) FILTER (WHERE l = 'werk') / count(DISTINCT t.obj_id), 2) AS pct_werk,
       count(DISTINCT p.provider) FILTER (WHERE l = 'werk') AS providers_werk,
       min(t.obj_id) FILTER (WHERE l = 'werk') AS example_obj_id
FROM t
LEFT JOIN prov p USING (obj_id)
LEFT JOIN sector_labels s ON s.sector = t.sector
GROUP BY t.sector, s.sector_label
ORDER BY t.sector;
