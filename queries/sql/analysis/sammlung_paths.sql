-- sammlung_paths: values of the portal view field flex_mus_neu_450 "Sammlung" that look like a path or list
-- builds on view_sammlung_coverage.sql and sammlung_values.sql). Run with --root data/analysis.
-- separator = the first of ' > ', ';', ' / ', '/' found in the value (in that order; '/' = slash without spaces,
-- which also catches words such as "Künstler/in").
-- stable prefix = the first part (text before the separator, trimmed) is shared by at least 2 distinct path values of
-- the same provider, e.g. 'Kunst- und Kulturgeschichtliche Sammlungen; Münzkabinett'.
-- Rows: level 'all', 'sector' or 'provider' (sector x provider-name); pct_of_field_records = path records / records
-- with Sammlung in the same row; examples = 3 distinct path values (lowest hash).
-- sector is grouped as text (DuckDB perfect-hash aggregate error on GROUPING SETS, 2026-12-12).
WITH v AS (
    SELECT DISTINCT r.sector::VARCHAR AS sector, r.obj_id, o.provider_id, trim(r.value) AS val
    FROM record_fields r JOIN (SELECT obj_id, provider_id FROM objects) o USING (obj_id)
    WHERE r.block = 'view' AND r.field_key = 'flex_mus_neu_450' AND nullif(trim(r.value), '') IS NOT NULL
),
p AS (
    SELECT *,
           CASE WHEN contains(val, ' > ') THEN ' > ' WHEN contains(val, ';') THEN ';'
                WHEN contains(val, ' / ') THEN ' / ' WHEN contains(val, '/') THEN '/' END AS sep
    FROM v
),
pp AS (
    SELECT *, CASE WHEN sep IS NOT NULL THEN trim(split_part(val, sep, 1)) END AS first_part FROM p
),
prefix_stats AS (
    SELECT provider_id, first_part, count(DISTINCT val) AS n_vals_with_prefix
    FROM pp WHERE sep IS NOT NULL GROUP BY provider_id, first_part
),
f AS (
    SELECT pp.*, coalesce(ps.n_vals_with_prefix >= 2, false) AS stable_prefix
    FROM pp LEFT JOIN prefix_stats ps USING (provider_id, first_part)
),
pname AS (
    SELECT provider_id, min(value) AS provider_name FROM providers
    WHERE json_path = 'provider-info.provider-name' GROUP BY provider_id
),
agg AS (
    SELECT sector, provider_id, GROUPING(sector, provider_id) AS g,
           count(DISTINCT obj_id) AS n_field_records,
           count(DISTINCT obj_id) FILTER (WHERE sep IS NOT NULL) AS n_path_records,
           count(DISTINCT val) FILTER (WHERE sep IS NOT NULL) AS n_path_values,
           count(DISTINCT obj_id) FILTER (WHERE sep = ' > ') AS n_rec_sep_gt,
           count(DISTINCT obj_id) FILTER (WHERE sep = ';') AS n_rec_sep_semicolon,
           count(DISTINCT obj_id) FILTER (WHERE sep = ' / ') AS n_rec_sep_spaced_slash,
           count(DISTINCT obj_id) FILTER (WHERE sep = '/') AS n_rec_sep_slash,
           count(DISTINCT val) FILTER (WHERE stable_prefix) AS n_path_values_stable_prefix,
           count(DISTINCT obj_id) FILTER (WHERE stable_prefix) AS n_records_stable_prefix,
           count(DISTINCT first_part) FILTER (WHERE stable_prefix) AS n_stable_prefixes,
           list(DISTINCT val) FILTER (WHERE sep IS NOT NULL) AS path_vals
    FROM f GROUP BY GROUPING SETS ((), (sector), (sector, provider_id))
)
SELECT CASE g WHEN 3 THEN 'all' WHEN 1 THEN 'sector' ELSE 'provider' END AS level,
       a.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = a.sector), 'All') AS sector_label,
       a.provider_id, pn.provider_name,
       n_field_records, n_path_records, round(100.0 * n_path_records / n_field_records, 2) AS pct_of_field_records,
       n_path_values, n_rec_sep_gt, n_rec_sep_semicolon, n_rec_sep_spaced_slash, n_rec_sep_slash,
       n_path_values_stable_prefix, n_records_stable_prefix, n_stable_prefixes,
       array_to_string(list_sort(path_vals, 'ASC')[1:3], ' | ') AS examples
FROM agg a LEFT JOIN pname pn USING (provider_id)
WHERE g > 0 OR n_path_records > 0
ORDER BY g DESC, a.sector::BIGINT, n_path_records DESC;
