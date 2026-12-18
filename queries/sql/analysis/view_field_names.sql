-- view_field_names: portal view field ids that carry more than one display name within a sector,
-- one row per sector × field id × display name.
-- Shows whether the names are spelling variants or a change of meaning: records and values per name,
-- the mapping versions each name occurs in, and one example value.
-- records_of_id: records with the id in the sector under any name (a record may carry two names).
WITH v AS (
    SELECT r.sector, r.field_key, r.field_name, r.usage, r.obj_id, r.value, o.mapping_version
    FROM record_fields r
    JOIN objects o USING (obj_id)
    WHERE r.block = 'view' AND r.field_key IS NOT NULL
),
multi AS (
    SELECT sector, field_key, count(DISTINCT obj_id) AS records_of_id
    FROM v
    GROUP BY sector, field_key
    HAVING count(DISTINCT field_name) > 1
),
per_name AS (
    SELECT v.sector, v.field_key, v.field_name,
           string_agg(DISTINCT v.usage, ' | ' ORDER BY v.usage) AS usages,
           count(DISTINCT v.obj_id) AS records,
           count(*) AS field_values,
           count(DISTINCT v.mapping_version) AS n_mapping_versions,
           string_agg(DISTINCT v.mapping_version, ' | ' ORDER BY v.mapping_version) AS mapping_versions,
           min(v.value) AS example
    FROM v
    SEMI JOIN multi m ON v.sector = m.sector AND v.field_key = m.field_key
    GROUP BY v.sector, v.field_key, v.field_name
)
SELECT p.sector, sl.sector_label, p.field_key, p.field_name, p.usages,
       p.records, p.field_values, m.records_of_id,
       p.n_mapping_versions, p.mapping_versions, p.example
FROM per_name p
JOIN multi m ON p.sector = m.sector AND p.field_key = m.field_key
LEFT JOIN sector_labels sl ON p.sector = sl.sector
ORDER BY p.sector, p.field_key, p.records DESC
