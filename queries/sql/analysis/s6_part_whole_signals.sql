-- s6_part_whole_signals: part-whole relations in Museum (sector 6) records, overall and for musical instruments,
-- for the ArCo CQs "accessories of musical instrument X" and "objects with more than N parts" ([SLIDES] after Dryrun,
-- Run with --root data/analysis.
-- Part-whole signal: ProvidedCHO isPartOf, the only part-whole property in sector 6 (no hasPart, no relation, no
-- hierarchyType). Value kinds: ext_uri to a DDB item (parent = /item/<obj_id>) or literal (a collection name, not a part).
-- Musical instrument = ProvidedCHO dcType or hasType label starting with 'Musikinstrument' (AAT or text), or a
-- dcTermsSubject label 'Musikinstrument'. Accessory-like = dcType, hasType or dcTermsSubject label containing
-- 'zubehör', 'bogen', 'mundstück', 'etui', 'kasten', 'blatt', 'saite' or 'futteral'.
-- Output: long format (metric, value, base, pct); children per parent counted over sector-6 child records.
WITH s6 AS (SELECT obj_id FROM objects WHERE sector = 6),
cho AS (
    SELECT s.obj_id, s.property, s.value_kind, s.target_uri, lower(coalesce(s.label, '')) AS lab
    FROM statements s JOIN s6 USING (obj_id)
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('isPartOf', 'dcType', 'hasType', 'dcTermsSubject')
),
instr AS (
    SELECT DISTINCT obj_id FROM cho
    WHERE (property IN ('dcType', 'hasType') AND lab LIKE 'musikinstrument%')
       OR (property = 'dcTermsSubject' AND lab = 'musikinstrument')
),
accessory AS (
    SELECT DISTINCT obj_id FROM cho
    WHERE property IN ('dcType', 'hasType', 'dcTermsSubject')
      AND regexp_matches(lab, 'zubehör|bogen|mundstück|etui|kasten|blatt|saite|futteral')
),
part_of AS (
    SELECT DISTINCT obj_id, regexp_extract(target_uri, '/item/([A-Z0-9]+)', 1) AS parent_id
    FROM cho WHERE property = 'isPartOf' AND value_kind = 'ext_uri' AND target_uri LIKE '%deutsche-digitale-bibliothek.de/item/%'
),
partof_literal AS (SELECT DISTINCT obj_id FROM cho WHERE property = 'isPartOf' AND value_kind = 'literal'),
parents AS (
    SELECT p.parent_id, count(DISTINCT p.obj_id) AS n_children,
           count(DISTINCT p.obj_id) FILTER (WHERE a.obj_id IS NOT NULL) AS n_accessory_children,
           any_value(o.sector) AS parent_sector,
           bool_or(i.obj_id IS NOT NULL) AS parent_is_instr,
           count(DISTINCT p.obj_id) FILTER (WHERE ic.obj_id IS NOT NULL) AS n_instr_children
    FROM part_of p
    LEFT JOIN objects o ON o.obj_id = p.parent_id
    LEFT JOIN instr i ON i.obj_id = p.parent_id
    LEFT JOIN instr ic ON ic.obj_id = p.obj_id
    LEFT JOIN accessory a ON a.obj_id = p.obj_id
    GROUP BY p.parent_id
),
n AS (SELECT (SELECT count(*) FROM s6) AS n_s6, (SELECT count(*) FROM instr) AS n_instr,
             (SELECT count(*) FROM parents) AS n_parents)
SELECT metric, value, base, round(100.0 * value / nullif(base_n, 0), 3) AS pct FROM (
    SELECT 1 AS ord, 'records sector 6' AS metric, n_s6 AS value, 'sector 6' AS base, n_s6 AS base_n FROM n
    UNION ALL SELECT 2, 'records with isPartOf to a DDB item (child)', (SELECT count(DISTINCT obj_id) FROM part_of), 'sector 6', n_s6 FROM n
    UNION ALL SELECT 3, 'records with isPartOf literal (collection name, not a part)', (SELECT count(*) FROM partof_literal), 'sector 6', n_s6 FROM n
    UNION ALL SELECT 4, 'distinct parents', n_parents, 'parents', n_parents FROM n
    UNION ALL SELECT 5, 'parents present in the corpus', (SELECT count(*) FROM parents WHERE parent_sector IS NOT NULL), 'parents', n_parents FROM n
    UNION ALL SELECT 6, 'parents in sector 6', (SELECT count(*) FROM parents WHERE parent_sector = 6), 'parents', n_parents FROM n
    UNION ALL SELECT 7, 'parents with 1 child', (SELECT count(*) FROM parents WHERE n_children = 1), 'parents', n_parents FROM n
    UNION ALL SELECT 8, 'parents with 2 children', (SELECT count(*) FROM parents WHERE n_children = 2), 'parents', n_parents FROM n
    UNION ALL SELECT 9, 'parents with more than 2 children', (SELECT count(*) FROM parents WHERE n_children > 2), 'parents', n_parents FROM n
    UNION ALL SELECT 10, 'parents with more than 10 children', (SELECT count(*) FROM parents WHERE n_children > 10), 'parents', n_parents FROM n
    UNION ALL SELECT 11, 'max children of one parent', (SELECT max(n_children) FROM parents), 'parents', NULL FROM n
    UNION ALL SELECT 12, 'children under parents with more than 2 children', (SELECT sum(n_children) FROM parents WHERE n_children > 2), 'sector 6', n_s6 FROM n
    UNION ALL SELECT 20, 'musical instrument records', n_instr, 'sector 6', n_s6 FROM n
    UNION ALL SELECT 21, 'musical instruments via dcType/hasType', (SELECT count(DISTINCT obj_id) FROM cho WHERE property IN ('dcType','hasType') AND lab LIKE 'musikinstrument%'), 'musical instruments', n_instr FROM n
    UNION ALL SELECT 22, 'musical instruments via dcTermsSubject only', (SELECT count(*) FROM instr WHERE obj_id NOT IN (SELECT obj_id FROM cho WHERE property IN ('dcType','hasType') AND lab LIKE 'musikinstrument%')), 'musical instruments', n_instr FROM n
    UNION ALL SELECT 23, 'musical instruments with isPartOf to a DDB item (instrument is a part)', (SELECT count(*) FROM part_of JOIN instr USING (obj_id)), 'musical instruments', n_instr FROM n
    UNION ALL SELECT 24, 'musical instruments that are a parent (have parts)', (SELECT count(*) FROM parents WHERE parent_is_instr), 'musical instruments', n_instr FROM n
    UNION ALL SELECT 25, 'musical instrument parents with more than 2 children', (SELECT count(*) FROM parents WHERE parent_is_instr AND n_children > 2), 'musical instruments', n_instr FROM n
    UNION ALL SELECT 26, 'children of musical instrument parents', (SELECT coalesce(sum(n_children), 0) FROM parents WHERE parent_is_instr), 'sector 6', n_s6 FROM n
    UNION ALL SELECT 27, 'accessory-like children of musical instrument parents', (SELECT coalesce(sum(n_accessory_children), 0) FROM parents WHERE parent_is_instr), 'sector 6', n_s6 FROM n
    UNION ALL SELECT 28, 'accessory-like records (any parent or none)', (SELECT count(*) FROM accessory), 'sector 6', n_s6 FROM n
    UNION ALL SELECT 29, 'accessory-like records with isPartOf to a DDB item', (SELECT count(*) FROM accessory JOIN part_of USING (obj_id)), 'sector 6', n_s6 FROM n
)
ORDER BY ord;
