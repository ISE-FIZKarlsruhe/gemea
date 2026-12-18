-- view_field_inventory: portal view fields (view.item.fields) per sector × field id, ranked by coverage
-- One row per sector and field id, unlike view_fields (one row per id × name × usage):
-- records, values, values per record, share of the sector's records, the usages and display names the id has.
-- n_names > 1: the id carries more than one display name in that sector (meaning may change).
-- uri_values: values whose value_kind is 'uri'; link_values: values containing an HTML anchor (<a href=…>).
-- coverage_rank: rank within the sector by records (1 = most records).
WITH sector_records AS (
    SELECT sector, count(*) AS sector_records FROM objects GROUP BY sector
),
f AS (
    SELECT r.sector, r.field_key,
           count(DISTINCT r.obj_id) AS records,
           count(*) AS field_values,
           count(*) FILTER (WHERE r.value_kind = 'uri') AS uri_values,
           count(*) FILTER (WHERE r.value LIKE '%<a href=%') AS link_values,
           count(DISTINCT r.usage) AS n_usages,
           string_agg(DISTINCT r.usage, ' | ' ORDER BY r.usage) AS usages,
           count(DISTINCT r.field_name) AS n_names,
           string_agg(DISTINCT r.field_name, ' | ' ORDER BY r.field_name) AS field_names
    FROM record_fields r
    WHERE r.block = 'view' AND r.field_key IS NOT NULL
    GROUP BY r.sector, r.field_key
)
SELECT f.sector, sl.sector_label, f.field_key, f.field_names, f.n_names, f.usages, f.n_usages,
       f.records,
       round(f.records / sr.sector_records::DOUBLE, 6) AS share_of_sector_records,
       f.field_values,
       round(f.field_values / f.records::DOUBLE, 2) AS values_per_record,
       f.uri_values, f.link_values,
       sr.sector_records,
       rank() OVER (PARTITION BY f.sector ORDER BY f.records DESC) AS coverage_rank
FROM f
JOIN sector_records sr USING (sector)
LEFT JOIN sector_labels sl USING (sector)
ORDER BY f.sector, coverage_rank, f.field_key
