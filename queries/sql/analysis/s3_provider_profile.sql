-- s3_provider_profile: what each sector 3 (Monument protection) provider delivers, one row per provider:
-- records, dataset, top three dc:type values with counts, and how many records fill each ProvidedCHO field
-- that a monument model would need (event via hasMet, spatial, currentLocation, description, creator/contributor).
WITH name AS (
    SELECT provider_id, any_value(value) AS provider_name
    FROM providers WHERE json_path = 'provider-info.provider-name' GROUP BY 1
),
ds AS (
    SELECT provider_id, string_agg(DISTINCT dataset_label, ' | ') AS datasets
    FROM objects WHERE sector = 3 GROUP BY 1
),
dct AS (
    SELECT o.provider_id, s.label AS dctype, count(DISTINCT o.obj_id) AS n
    FROM objects o
    JOIN statements s ON s.obj_id = o.obj_id AND s.sector = 3
     AND s.class = 'ProvidedCHO' AND s.property = 'dcType'
    WHERE o.sector = 3
    GROUP BY 1, 2
),
top AS (
    SELECT provider_id, string_agg(dctype || ' (' || n || ')', '; ' ORDER BY n DESC) AS top_dctypes
    FROM (SELECT * FROM dct QUALIFY row_number() OVER (PARTITION BY provider_id ORDER BY n DESC) <= 3)
    GROUP BY 1
),
cov AS (
    SELECT o.provider_id,
           count(DISTINCT o.obj_id) AS n_records,
           count(DISTINCT o.obj_id) FILTER (WHERE o.mediatype = 2) AS n_image,
           count(DISTINCT o.obj_id) FILTER (WHERE s.property = 'hasMet') AS n_event,
           count(DISTINCT o.obj_id) FILTER (WHERE s.property = 'spatial') AS n_spatial,
           count(DISTINCT o.obj_id) FILTER (WHERE s.property = 'currentLocation') AS n_current_location,
           count(DISTINCT o.obj_id) FILTER (WHERE s.property = 'description') AS n_description,
           count(DISTINCT o.obj_id) FILTER (WHERE s.property IN ('creator', 'contributor')) AS n_agent
    FROM objects o
    LEFT JOIN statements s ON s.obj_id = o.obj_id AND s.sector = 3 AND s.class = 'ProvidedCHO'
    WHERE o.sector = 3
    GROUP BY 1
)
SELECT c.provider_id, n.provider_name, d.datasets, t.top_dctypes, c.*  EXCLUDE (provider_id)
FROM cov c
LEFT JOIN name n USING (provider_id)
LEFT JOIN ds d USING (provider_id)
LEFT JOIN top t USING (provider_id)
ORDER BY c.n_records DESC
