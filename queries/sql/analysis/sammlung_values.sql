-- sammlung_values: what the portal display field flex_mus_neu_450 "Sammlung" names, per sector
-- One row per sector × value, top 40 values per sector by records.
-- field_records: records in the sector with the field; distinct_values: distinct values of the field in the sector.
-- share_of_field_records: records with this value / field_records.
-- example_obj_id, example_title: one record carrying the value (smallest obj_id) and its ProvidedCHO title.
WITH v AS (
    SELECT sector, obj_id, value
    FROM record_fields
    WHERE block = 'view' AND field_key = 'flex_mus_neu_450'
),
totals AS (
    SELECT sector, count(DISTINCT obj_id) AS field_records, count(DISTINCT value) AS distinct_values
    FROM v GROUP BY sector
),
per_value AS (
    SELECT sector, value, count(DISTINCT obj_id) AS records, min(obj_id) AS example_obj_id
    FROM v GROUP BY sector, value
),
top AS (
    SELECT p.*, rank() OVER (PARTITION BY p.sector ORDER BY p.records DESC) AS value_rank
    FROM per_value p
    QUALIFY value_rank <= 40
),
titles AS (
    SELECT s.obj_id, min(s.label) AS example_title
    FROM statements s
    WHERE s.class = 'ProvidedCHO' AND s.property = 'title'
      AND s.obj_id IN (SELECT example_obj_id FROM top)
    GROUP BY s.obj_id
)
SELECT p.sector, sl.sector_label, p.value, p.records,
       round(p.records / t.field_records::DOUBLE, 6) AS share_of_field_records,
       t.field_records, t.distinct_values, p.value_rank,
       p.example_obj_id, ti.example_title
FROM top p
JOIN totals t USING (sector)
LEFT JOIN titles ti ON ti.obj_id = p.example_obj_id
LEFT JOIN sector_labels sl USING (sector)
ORDER BY p.sector, value_rank, p.value
