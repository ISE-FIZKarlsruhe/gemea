-- view_relation_value_labels: leading value labels of the portal view field flex_mus_neu_330 "Verwandtes Objekt/
-- Literatur" ("Teil von:", "Serie:", "Literatur zum Typ:", "beschrieben in:", "Repro aus:" …), per sector, for step 3
-- Run with --root data/analysis.
-- Leading label = text before the first ':' when it is 1-40 characters long and has no '/' (so URLs do not count);
-- '(no label)' otherwise. Counted over content values (resource leaves left out). One example value per label.
-- Only labels with at least 10 values in the row's sector (or overall, for the All rows) are kept.
-- sector is grouped as text (DuckDB perfect-hash aggregate error on GROUPING SETS, 2026-12-12).
WITH v AS (
    SELECT o.sector::VARCHAR AS sector, r.obj_id, trim(r.value) AS val,
           coalesce(nullif(regexp_extract(trim(r.value), '^([^:/]{1,40}):', 1), ''), '(no label)') AS lead
    FROM record_fields r JOIN objects o USING (obj_id)
    WHERE r.block = 'view' AND r.field_key = 'flex_mus_neu_330' AND r.json_path LIKE '%.content'
      AND nullif(trim(r.value), '') IS NOT NULL
),
agg AS (
    SELECT sector, trim(lead) AS lead, count(*) AS n_values, count(DISTINCT obj_id) AS n_records,
           arg_min(val, hash(obj_id || val)) AS example_value
    FROM v GROUP BY GROUPING SETS ((sector, trim(lead)), (trim(lead)))
)
SELECT a.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = a.sector), 'All') AS sector_label,
       lead AS leading_label, n_values, n_records, example_value
FROM agg a
WHERE n_values >= 10
ORDER BY a.sector::BIGINT NULLS FIRST, n_values DESC;
