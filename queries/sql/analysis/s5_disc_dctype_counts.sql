-- s5_disc_dctype_counts: Media Library (sector 5) records whose dc:type is "Schallplatte" or "Schellackplatte"
-- (ProvidedCHO.dcType label, case-insensitive exact match), split by value kind and target concept, plus a total
-- per label (value_kind 'ALL'; a record with the label as both literal and URI counts once there).
-- For the vinyl/shellac WEMI example of "[SLIDES] after Dryrun"; examples in s5_disc_examples.
-- Run from the gemea folder with --root data/analysis.
WITH hits AS (
    SELECT obj_id, CASE lower(trim(label)) WHEN 'schallplatte' THEN 'Schallplatte' ELSE 'Schellackplatte' END AS dc_type,
           value_kind, target_uri
    FROM statements
    WHERE sector = 5 AND class = 'ProvidedCHO' AND property = 'dcType'
      AND lower(trim(label)) IN ('schallplatte', 'schellackplatte')
)
SELECT * FROM (
    SELECT dc_type, value_kind, target_uri, count(DISTINCT obj_id) AS n_records FROM hits GROUP BY ALL
    UNION ALL
    SELECT dc_type, 'ALL', NULL, count(DISTINCT obj_id) FROM hits GROUP BY ALL
)
ORDER BY dc_type, value_kind = 'ALL', n_records DESC;
