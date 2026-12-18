-- RETIRED (sprint-01 draft 21, gemea #44, 2026-12-15): reads config/transform/lookup_dctype_to_class.csv, deleted with
-- MOCHO v2.0 (cls-D52 decision 1: dc:type is not read). Kept as the record of its CSV; run_queries.py does not pick it up.
-- werk_links_work_class_source: for the records the Werk linker linked to a GND Work (rerun-d38,
-- status = linked), per sector, media type and type_group: how many records there are, and how many
-- would get a Work class from config/transform/lookup_dctype_to_class.csv (media type x sector x
-- dc:type, column rdf_type_w), with sector-specific rows taking priority over sector "any".
-- Question: can that lookup replace type_group as the source of the Work class (cls-D10 decision 2)?
-- The linked rows come from data/processed/nerl-gnd/rerun-d38/werk_links.csv (gitignored run output).
WITH links AS (
    SELECT DISTINCT obj_id, type_group
    FROM read_csv('data/processed/nerl-gnd/rerun-d38/werk_links.csv', header = true, all_varchar = true)
    WHERE status = 'linked'
),
lookup AS (
    SELECT replace(mediatype, 'http://ddb.vocnet.org/medientyp/mt', '') AS mt,
           CASE WHEN sector = 'any' THEN NULL
                ELSE CAST(replace(sector, 'http://ddb.vocnet.org/sparte/sparte', '') AS BIGINT) END AS sec,
           dc_type_de, nullif(rdf_type_w, '') AS rdf_type_w
    FROM read_csv('config/transform/lookup_dctype_to_class.csv', header = true, all_varchar = true)
    WHERE mediatype <> 'any'
),
objs AS (
    SELECT l.obj_id, l.type_group, o.sector, o.mediatype
    FROM links l JOIN objects o USING (obj_id)
),
dctypes AS (
    SELECT DISTINCT s.obj_id, trim(s.label) AS dc_type
    FROM statements s JOIN links USING (obj_id)
    WHERE s.class = 'ProvidedCHO' AND s.property = 'dcType' AND s.label IS NOT NULL
),
hits AS (
    SELECT o.obj_id,
           max(CASE WHEN k.sec IS NOT NULL THEN k.rdf_type_w END) AS w_sector,
           max(CASE WHEN k.sec IS NULL THEN k.rdf_type_w END) AS w_any,
           count(k.dc_type_de) > 0 AS dc_type_in_lookup
    FROM objs o
    LEFT JOIN dctypes d USING (obj_id)
    LEFT JOIN lookup k
      ON lpad(CAST(o.mediatype AS VARCHAR), 3, '0') = k.mt
     AND (k.sec = o.sector OR k.sec IS NULL)
     AND k.dc_type_de = d.dc_type
    GROUP BY o.obj_id
)
SELECT o.sector, o.mediatype, o.type_group,
       count(*) AS n_linked_records,
       count(*) FILTER (WHERE h.dc_type_in_lookup) AS n_dc_type_in_lookup,
       count(*) FILTER (WHERE coalesce(h.w_sector, h.w_any) IS NOT NULL) AS n_with_lookup_work_class,
       string_agg(DISTINCT coalesce(h.w_sector, h.w_any), ' | ') AS lookup_work_classes
FROM objs o JOIN hits h USING (obj_id)
GROUP BY ALL
ORDER BY n_linked_records DESC;
