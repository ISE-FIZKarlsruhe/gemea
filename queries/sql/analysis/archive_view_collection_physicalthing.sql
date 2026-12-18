-- archive_view_collection_physicalthing: for sector 1 (Archive) records with the portal view field "Sammlung"
-- (flex_mus_neu_450) or "Bestand" (flex_arch_001), whether the value is already in DDB-EDM as the title of an
-- edm:PhysicalThing node of the same record (hierarchy ancestor); if so, the sector 1 hierarchy specs cover it
--. Run with --root data/analysis.
-- Normalisation: trim, lower-case, whitespace runs collapsed to one space (value and title alike).
-- match (best per record and field, in this order):
--   equal          value = a PhysicalThing title
--   value_contains value contains a PhysicalThing title (e.g. shelfmark + title); titles under 4 characters skipped
--   title_contains a PhysicalThing title contains the value; values under 4 characters skipped
--   no_match       the record has PhysicalThing titles, none matches
--   no_physthing   the record has no PhysicalThing title
-- section 'match': records and distinct values per field and match (pct = share of the field's records).
-- section 'example': per field, the 10 most frequent no_match values, with records and one PhysicalThing title.
-- section 'parent' (no_physthing records only): their isPartOf is a DDB item URI (ext_uri); one hop to that parent
--   record: parent missing from the corpus, or present with its ProvidedCHO title equal to / containing / contained
--   in the value, or not matching; with the parent's hierarchy type (htype_labels).
WITH v AS (
    SELECT DISTINCT CASE field_key WHEN 'flex_mus_neu_450' THEN 'Sammlung' ELSE 'Bestand' END AS field,
           obj_id, trim(value) AS val, lower(regexp_replace(trim(value), '\s+', ' ', 'g')) AS k
    FROM record_fields
    WHERE block = 'view' AND sector = 1 AND field_key IN ('flex_mus_neu_450', 'flex_arch_001')
      AND nullif(trim(value), '') IS NOT NULL
),
pt AS (
    SELECT DISTINCT obj_id, trim(label) AS title, lower(regexp_replace(trim(label), '\s+', ' ', 'g')) AS k
    FROM statements SEMI JOIN (SELECT DISTINCT obj_id FROM v) x USING (obj_id)
    WHERE sector = 1 AND class = 'PhysicalThing' AND property = 'title' AND nullif(trim(label), '') IS NOT NULL
),
m AS (
    SELECT v.field, v.obj_id, v.val,
           CASE WHEN count(pt.k) = 0 THEN 'no_physthing'
                WHEN bool_or(pt.k = v.k) THEN 'equal'
                WHEN bool_or(length(pt.k) >= 4 AND contains(v.k, pt.k)) THEN 'value_contains'
                WHEN bool_or(length(v.k) >= 4 AND contains(pt.k, v.k)) THEN 'title_contains'
                ELSE 'no_match' END AS match,
           min(pt.title) AS a_title
    FROM v LEFT JOIN pt USING (obj_id)
    GROUP BY v.field, v.obj_id, v.val
),
rec AS (
    -- a record with several values of one field takes its best match
    SELECT field, obj_id, CASE min(CASE match WHEN 'equal' THEN 1 WHEN 'value_contains' THEN 2 WHEN 'title_contains' THEN 3
                                   WHEN 'no_match' THEN 4 ELSE 5 END)
                          WHEN 1 THEN 'equal' WHEN 2 THEN 'value_contains' WHEN 3 THEN 'title_contains'
                          WHEN 4 THEN 'no_match' ELSE 'no_physthing' END AS match
    FROM m GROUP BY field, obj_id
),
tot AS (SELECT field, count(*) AS n FROM rec GROUP BY field),
par AS (
    SELECT DISTINCT m.field, m.obj_id, m.val, lower(regexp_replace(m.val, '\s+', ' ', 'g')) AS k,
           regexp_extract(s.target_uri, '/item/([A-Z0-9]{32})', 1) AS parent_id
    FROM m JOIN statements s ON s.obj_id = m.obj_id
    WHERE m.match = 'no_physthing' AND s.sector = 1 AND s.class = 'ProvidedCHO' AND s.property = 'isPartOf'
      AND s.target_uri IS NOT NULL
),
ptitle AS (
    SELECT obj_id AS parent_id, lower(regexp_replace(trim(label), '\s+', ' ', 'g')) AS k
    FROM statements SEMI JOIN (SELECT DISTINCT parent_id AS obj_id FROM par) x USING (obj_id)
    WHERE class = 'ProvidedCHO' AND property = 'title' AND nullif(trim(label), '') IS NOT NULL
),
pm AS (
    SELECT p.field, p.obj_id, coalesce(hl.htype_label, '(none)') AS parent_htype,
           CASE WHEN o.obj_id IS NULL THEN 'parent_missing'
                WHEN bool_or(t.k = p.k) THEN 'parent_equal'
                WHEN bool_or(length(t.k) >= 4 AND contains(p.k, t.k)) THEN 'parent_value_contains'
                WHEN bool_or(length(p.k) >= 4 AND contains(t.k, p.k)) THEN 'parent_title_contains'
                ELSE 'parent_no_match' END AS match
    FROM par p LEFT JOIN (SELECT obj_id, hierarchy_type FROM objects) o ON o.obj_id = p.parent_id
    LEFT JOIN htype_labels hl ON hl.hierarchy_type = o.hierarchy_type
    LEFT JOIN ptitle t ON t.parent_id = p.parent_id
    GROUP BY p.field, p.obj_id, p.val, p.parent_id, o.obj_id, hl.htype_label
)
SELECT 'match' AS section, r.field, r.match, NULL AS value, NULL AS a_physicalthing_title,
       count(*) AS n_records, (SELECT count(DISTINCT val) FROM m WHERE m.field = r.field AND m.match = r.match) AS n_values,
       round(100.0 * count(*) / any_value(t.n), 2) AS pct
FROM rec r JOIN tot t USING (field) GROUP BY r.field, r.match
UNION ALL
SELECT 'example', field, 'no_match', val, a_title, n, NULL, NULL FROM (
    SELECT field, val, count(*) AS n, min(a_title) AS a_title,
           row_number() OVER (PARTITION BY field ORDER BY count(*) DESC, val) AS rk
    FROM m WHERE match = 'no_match' GROUP BY field, val)
WHERE rk <= 10
UNION ALL
SELECT 'parent', field, match, parent_htype, NULL, count(DISTINCT obj_id), NULL, NULL
FROM pm GROUP BY field, match, parent_htype
ORDER BY section DESC, field, n_records DESC;
