-- agent_unlinked_names_by_provider: agent values without a GND link (link_state other_uri, internal_id, literal as
-- in agent_gnd_link_state), per sector and data provider: values, records, distinct name strings, and distinct
-- name keys. Name string = the value's label as delivered (direct paths: the ProvidedCHO literal or the target's
-- prefLabel; event path: the participant's prefLabel), trimmed. On the direct paths the label often carries DDB role
-- suffixes, e.g. "Deutsche Grammophon Gesellschaft (Publication (Event)) (Verlag)", so the exact count overstates
-- names; name key = parenthesised parts dropped, lower case, tokens sorted (as agent_path_checks, DDBEDM-15).
-- Values without any label are counted in n_values but not in the name columns. Providers by objects.provider_id,
-- name from providers (provider-info.provider-name). Sector 0 = all sectors (a provider in two sectors appears in both).
-- Run from the gemea folder with --root data/analysis.
WITH vals AS (
    SELECT sector::INTEGER AS sector, obj_id, label, value_kind, target_uri
    FROM statements
    WHERE (class = 'ProvidedCHO' AND property IN ('creator', 'contributor', 'dcPublisher'))
       OR (class = 'Event' AND property = 'P11_had_participant')
),
unlinked AS (
    SELECT v.sector, o.provider_id, v.obj_id, nullif(trim(v.label), '') AS name,
           nullif(array_to_string(list_sort(string_split(trim(regexp_replace(lower(
               regexp_replace(v.label, '\([^()]*(\([^()]*\)[^()]*)*\)', ' ', 'g')), '[^[:alnum:]]+', ' ', 'g')), ' ')), ' '), '') AS name_key
    FROM vals v JOIN objects o ON o.obj_id = v.obj_id AND o.sector::INTEGER = v.sector
    WHERE NOT (v.value_kind IN ('node_ext', 'ext_uri') AND v.target_uri LIKE '%d-nb.info/gnd/%')
),
per AS (
    SELECT sector, provider_id, count(*) AS n_values, count(DISTINCT obj_id) AS n_records,
           count(DISTINCT name) AS n_distinct_names, count(DISTINCT name_key) AS n_distinct_name_keys
    FROM unlinked GROUP BY ALL
),
total AS (
    SELECT 0 AS sector, '(all providers)' AS provider_id, count(*) AS n_values, count(DISTINCT obj_id) AS n_records,
           count(DISTINCT name) AS n_distinct_names, count(DISTINCT name_key) AS n_distinct_name_keys
    FROM unlinked
    UNION ALL
    SELECT sector, '(all providers)', count(*), count(DISTINCT obj_id), count(DISTINCT name), count(DISTINCT name_key)
    FROM unlinked GROUP BY sector
),
pname AS (
    SELECT sector::INTEGER AS sector, provider_id, min(value) AS provider_name
    FROM providers WHERE json_path = 'provider-info.provider-name' GROUP BY ALL
)
SELECT t.sector, coalesce(l.sector_label, 'All sectors') AS sector_label, t.provider_id, n.provider_name,
       t.n_values, t.n_records, t.n_distinct_names, t.n_distinct_name_keys,
       rank() OVER (PARTITION BY t.sector ORDER BY t.n_distinct_names DESC) - 1 AS rank_in_sector
FROM (SELECT * FROM total UNION ALL SELECT * FROM per) t
LEFT JOIN pname n USING (sector, provider_id)
LEFT JOIN sector_labels l USING (sector)
ORDER BY t.sector, rank_in_sector;
