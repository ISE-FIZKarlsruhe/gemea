-- RETIRED (sprint-01 draft 21, gemea #44, 2026-12-15): reads config/transform/lookup_dctype_to_class.csv, deleted with
-- MOCHO v2.0 (cls-D52 decision 1: dc:type is not read). Kept as the record of its CSV; run_queries.py does not pick it up.
-- lookup_dctype_profile: rows of config/transform/lookup_dctype_to_class.csv (media type x sector x dc:type
-- -> W/E/M/I class) per media type and sector: how many rows, how many carry a Work class (rdf_type_w) or a
-- Manifestation class (rdf_type_m), and which Work classes occur. For mocho cls-D10 decision 2 amendment and
-- cls-D12 (sectors 4 and 7 follow the dispatch), 2026-11-30. Reads only the config CSV, not the Parquet.
SELECT replace(mediatype, 'http://ddb.vocnet.org/medientyp/', '') AS mediatype,
       replace(sector, 'http://ddb.vocnet.org/sparte/', '') AS sector,
       count(*) AS n_rows,
       count(nullif(rdf_type_w, '')) AS n_with_work_class,
       count(nullif(rdf_type_m, '')) AS n_with_manifestation_class,
       string_agg(DISTINCT nullif(rdf_type_w, ''), ' | ') AS work_classes
FROM read_csv('config/transform/lookup_dctype_to_class.csv', header = true, all_varchar = true)
GROUP BY ALL
ORDER BY mediatype, sector;
