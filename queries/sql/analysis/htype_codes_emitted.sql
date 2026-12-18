-- htype_codes_emitted: the hierarchy type codes the transform emits as mocho:hierarchyType (gemea #25;
-- scripts/transform/emitters.py: one triple per space-separated code of ProvidedCHO.hierarchyType, "htype_" -> "ht"),
-- with vocnet URI and labels: the scope list for mocho's hierarchy type individuals.
-- Only class ProvidedCHO (PhysicalThing ancestors are not emitted); space-separated values split into one row per
-- code. One row per value:
--   value_kind      'htype code', or 'non-htype value' (a literal such as repository; the "htype_" -> "ht" rewrite
--                   leaves it unchanged and the transform would mint a broken IRI from it)
--   in_vocnet       the code is in data/reference/ddb-htypes.csv (view htype_labels)
--   in_mocho_draft  one of the 8 codes mocho's draft defines individuals for (ht030-ht034, ht036, ht037, ht048)
--   n_records       records carrying the code; sectors = the sectors it occurs in, with preferred labels
-- Run with --root data/analysis (or data/analysis_goethe_faust).
WITH
raw AS (
    SELECT sector::INTEGER AS sector, obj_id, trim(label) AS value FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'hierarchyType' AND label IS NOT NULL
),
-- most values are one code; only those with a space are split, which keeps the unnest small
codes AS (
    SELECT DISTINCT sector, obj_id, value AS code FROM raw WHERE value NOT LIKE '% %' AND value <> ''
    UNION
    SELECT DISTINCT sector, obj_id, trim(t.code) FROM raw, unnest(string_split(value, ' ')) AS t(code)
    WHERE value LIKE '% %' AND trim(t.code) <> ''
),
per_sector AS (
    SELECT code, sector, count(DISTINCT obj_id) AS n FROM codes GROUP BY ALL
),
totals AS (
    SELECT code, count(DISTINCT obj_id) AS n_records FROM codes GROUP BY code
),
ref AS (
    SELECT hierarchy_type AS code, htype_label AS label_en, htype_label_de AS label_de FROM htype_labels
)
SELECT CASE WHEN c.code LIKE 'htype\_%' ESCAPE '\' THEN 'htype code' ELSE 'non-htype value' END AS value_kind,
       c.code,
       CASE WHEN c.code LIKE 'htype\_%' ESCAPE '\'
            THEN 'http://ddb.vocnet.org/hierarchietyp/' || replace(c.code, 'htype_', 'ht') END AS vocnet_uri,
       r.label_en, r.label_de,
       r.code IS NOT NULL AS in_vocnet,
       replace(c.code, 'htype_', 'ht') IN ('ht030', 'ht031', 'ht032', 'ht033', 'ht034', 'ht036', 'ht037', 'ht048')
           AS in_mocho_draft,
       t.n_records,
       string_agg(c.sector || ' ' || l.sector_label || ' (' || c.n || ')', '; ' ORDER BY c.sector) AS sectors
FROM per_sector c
LEFT JOIN ref r ON r.code = c.code
JOIN totals t ON t.code = c.code
LEFT JOIN sector_labels l ON l.sector = c.sector
GROUP BY ALL
ORDER BY value_kind, c.code
