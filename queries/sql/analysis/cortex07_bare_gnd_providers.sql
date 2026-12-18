-- cortex07_bare_gnd_providers: who writes the bare GND prefix (`CORTEX-07 GND prefix without ID`), per sector,
-- provider and class.property, and the overlap with the draft-42 bare-GND set of bare_gnd_agent_event_match
--. Run with --root data/analysis.
-- Hit rule (unchanged from cortex_errors_by_version.sql): regexp_matches(target_uri, '^https?://d-nb\.info/gnd/?$').
-- section 'provider': per sector x provider_id (with provider-name) x class.property: values, records, one example
--   obj_id and label (lowest hash).
-- section 'overlap': per sector, CORTEX-07 records, and how many are in the draft-42 set (records with a ProvidedCHO
--   creator / contributor / dcPublisher bare-prefix value that has a non-empty label = the 'bare' CTE of
--   bare_gnd_agent_event_match).
WITH hit AS (
    SELECT sector, obj_id, class || '.' || property AS class_property, label
    FROM statements WHERE regexp_matches(target_uri, '^https?://d-nb\.info/gnd/?$')
),
d42 AS (
    SELECT DISTINCT obj_id FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('creator', 'contributor', 'dcPublisher')
      AND regexp_matches(target_uri, '^https?://d-nb\.info/gnd/?$') AND nullif(trim(label), '') IS NOT NULL
),
pname AS (
    SELECT provider_id, min(value) AS provider_name FROM providers
    WHERE json_path = 'provider-info.provider-name' GROUP BY provider_id
),
hp AS (
    SELECT h.*, o.provider_id FROM hit h JOIN (SELECT obj_id, provider_id FROM objects) o USING (obj_id)
),
rec AS (SELECT DISTINCT sector, obj_id FROM hit)
SELECT 'provider' AS section, hp.sector, l.sector_label, hp.provider_id, n.provider_name, class_property,
       count(*) AS n_values, count(DISTINCT obj_id) AS n_records, NULL::BIGINT AS n_records_in_draft42,
       arg_min(obj_id, hash(obj_id || coalesce(label, ''))) AS ex_obj_id,
       arg_min(label, hash(obj_id || coalesce(label, ''))) AS ex_label
FROM hp LEFT JOIN sector_labels l USING (sector) LEFT JOIN pname n USING (provider_id)
GROUP BY hp.sector, l.sector_label, hp.provider_id, n.provider_name, class_property
UNION ALL
SELECT 'overlap', r.sector, l.sector_label, NULL, NULL, NULL, NULL, count(*),
       count(*) FILTER (WHERE d.obj_id IS NOT NULL), NULL, NULL
FROM rec r LEFT JOIN d42 d USING (obj_id) LEFT JOIN sector_labels l USING (sector)
GROUP BY r.sector, l.sector_label
ORDER BY section DESC, sector, n_values DESC NULLS LAST;
