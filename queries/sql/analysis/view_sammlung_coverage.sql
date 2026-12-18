-- view_sammlung_coverage: coverage and shape of the portal view field flex_mus_neu_450 "Sammlung", per sector and per
-- provider, to judge whether it can encode collections.
-- Run with --root data/analysis.
-- Value = one record_fields row (block 'view', field_key flex_mus_neu_450, non-empty value), e.g.
-- 'Kiele, Irene [Malerei]; Kernbestand' (4PWICIFSFUMFNXTEVYU7PUDS65LIRXZQ).
-- with_semicolon = value contains ';' (a path or a list); with_bracket = value contains '[...]' (a qualifier).
-- level: 'all', 'sector' or 'provider' (sector x provider, provider name from the providers view).
-- example = value of the lowest-hash record.
-- sector is grouped as text: as BIGINT, DuckDB's perfect-hash aggregate fails on the GROUPING SETS (2026-12-12).
WITH v AS (
    SELECT r.obj_id, o.sector::VARCHAR AS sector, o.provider_id, trim(r.value) AS val
    FROM record_fields r JOIN objects o USING (obj_id)
    WHERE r.block = 'view' AND r.field_key = 'flex_mus_neu_450' AND nullif(trim(r.value), '') IS NOT NULL
),
pname AS (
    SELECT provider_id, min(value) AS provider_name FROM providers
    WHERE json_path = 'provider-info.provider-name' GROUP BY provider_id
),
agg AS (
    SELECT sector, provider_id, GROUPING(sector, provider_id) AS g,
           count(DISTINCT obj_id) AS n_records, count(*) AS n_values, count(DISTINCT val) AS n_distinct_values,
           count(*) FILTER (WHERE val LIKE '%;%') AS n_values_semicolon,
           count(*) FILTER (WHERE regexp_matches(val, '\[[^\]]+\]')) AS n_values_bracket,
           arg_min(obj_id, hash(obj_id)) AS example_obj_id, arg_min(val, hash(obj_id)) AS example_value
    FROM v GROUP BY GROUPING SETS ((), (sector), (sector, provider_id))
)
SELECT CASE g WHEN 3 THEN 'all' WHEN 1 THEN 'sector' ELSE 'provider' END AS level,
       a.sector::BIGINT AS sector, coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = a.sector), 'All') AS sector_label,
       a.provider_id, p.provider_name,
       n_records,
       CASE WHEN g = 1 THEN round(100.0 * n_records / (SELECT count(*) FROM objects o WHERE o.sector::VARCHAR = a.sector), 2) END AS pct_sector,
       n_values, n_distinct_values,
       n_values_semicolon, round(100.0 * n_values_semicolon / n_values, 2) AS pct_semicolon,
       n_values_bracket, round(100.0 * n_values_bracket / n_values, 2) AS pct_bracket,
       example_obj_id, example_value
FROM agg a LEFT JOIN pname p USING (provider_id)
ORDER BY g DESC, a.sector::BIGINT, n_records DESC;
