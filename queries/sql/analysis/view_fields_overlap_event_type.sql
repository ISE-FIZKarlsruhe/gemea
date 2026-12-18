-- view_fields_overlap_event_type: the 'event type' field group of view_fields_overlap.sql, run on its own because the
-- whole query did not finish in 21 h (2026-12-15). Same method and columns; only the fields list differs, and
-- Event hasType, whose label is NULL (the type is a URI), is compared by its LIDO label_en and label_de
-- (data/reference/lido-event-types.csv, alias URIs included; https read as http).
-- view_fields_overlap: how far selected portal view fields (record_fields, block 'view') are also present in DDB-EDM
--. Run with --root data/analysis.
-- Unit = record x field. Each field is compared with one group of DDB-EDM statements (cmp):
--   collection  flex_mus_neu_450, flex_arch_001/029/010/028, flex_bibl_004/010
--               vs ProvidedCHO isPartOf (link or text) and the hierarchy parents: PhysicalThing title (a node = link)
--   relation    flex_mus_neu_330 vs ProvidedCHO description (text only; DDB-EDM has no dc:relation / dcterms:relation)
--   provenance  flex_arch_006/007/037, flex_mus_neu_490 vs ProvidedCHO description (text only; no dcterms:provenance)
--   event type  flex_mus_neu_100 vs Event hasType (label of the type; a link when it has a resource)
--   agent       flex_mus_neu_110 vs Event P11_had_participant (agent prefLabel; a link when it has a resource)
--   place       flex_mus_neu_120 vs Event happenedAt / occuredAt (place prefLabel; a link when it has a resource)
-- "Same information" cannot be tested exactly (view values have no ids, and the view's content and resource leaves of
-- one value cannot be paired), so it is approximated per record:
--   same IRI   a view resource leaf equals a cmp target_uri of the record
--   same text  normalised texts (lower case, whitespace collapsed) are equal or one contains the other, cmp text at
--              least 3 characters; for description only "description contains the view text" counts
-- Categories (exclusive, per record x field):
--   b linked_same  same IRI, or same text on a cmp statement that is a link (has a resource / is a node)
--   c text_same    same text on a literal cmp statement only
--   x edm_other    DDB-EDM has a cmp statement for the record, but none matches
--   d edm_none     DDB-EDM has no cmp statement for the record
-- e: pct_view_iri = view resource leaves (and content values that are URIs) / view content values.
-- wer_role_not_in_creator (flex_mus_neu_110 only): records whose (wer) has a "(role)" with a letter, where no
-- ProvidedCHO creator / contributor text of the record contains that role text.
-- Values are counted distinct per record x field (a repeated identical value counts once).
-- f: up to 3 obj_ids of case d (lowest hash). sector is grouped as text (DuckDB perfect-hash aggregate error).
WITH fields(field_key, grp) AS (VALUES ('flex_mus_neu_100', 'event type')),
v AS (
    SELECT DISTINCT r.obj_id, r.field_key, f.grp,
           r.json_path LIKE '%.resource' OR r.value_kind = 'uri' AS is_iri,
           r.json_path LIKE '%.content' AS is_content,
           trim(r.value) AS val,
           regexp_replace(lower(trim(r.value)), '\s+', ' ', 'g') AS norm
    FROM record_fields r JOIN fields f USING (field_key)
    WHERE r.block = 'view' AND nullif(trim(r.value), '') IS NOT NULL
),
fnames AS (
    SELECT field_key, min(field_name) AS field_name FROM record_fields JOIN fields USING (field_key)
    WHERE block = 'view' GROUP BY field_key
),
need AS (SELECT DISTINCT obj_id, grp FROM v),
lido AS (
    -- LIDO event-type concept URIs and their alias URIs (' | '-separated), with the English and German labels
    SELECT uri, label_en, label_de FROM read_csv_auto('data/reference/lido-event-types.csv')
    UNION ALL
    SELECT trim(unnest(string_split(aliases, '|'))), label_en, label_de
    FROM read_csv_auto('data/reference/lido-event-types.csv') WHERE aliases IS NOT NULL
),
cmp_all AS (
    SELECT obj_id, 'collection' AS grp, target_uri IS NOT NULL AS is_ref, target_uri AS iri, label AS txt
    FROM statements WHERE class = 'ProvidedCHO' AND property = 'isPartOf'
    UNION ALL
    SELECT obj_id, 'collection', true, node_uri, label FROM statements WHERE class = 'PhysicalThing' AND property = 'title'
    UNION ALL
    SELECT obj_id, g.grp, false, NULL, label
    FROM statements, (VALUES ('relation'), ('provenance')) g(grp)
    WHERE class = 'ProvidedCHO' AND property = 'description'
    UNION ALL
    SELECT s.obj_id, 'event type', true, s.target_uri, l.lbl
    FROM statements s
    JOIN (SELECT uri, label_en AS lbl FROM lido UNION ALL SELECT uri, label_de FROM lido) l
         ON l.uri = replace(s.target_uri, 'https://', 'http://')
    WHERE s.class = 'Event' AND s.property = 'hasType'
    UNION ALL
    -- every hasType also once without a label, so a type missing from the LIDO list still counts as a cmp statement
    SELECT obj_id, 'event type', true, target_uri, NULL FROM statements WHERE class = 'Event' AND property = 'hasType'
),
cmp AS (SELECT c.* FROM cmp_all c SEMI JOIN need n ON n.obj_id = c.obj_id AND n.grp = c.grp),
cmpn AS (
    SELECT DISTINCT obj_id, grp, is_ref, iri, regexp_replace(lower(trim(txt)), '\s+', ' ', 'g') AS norm FROM cmp
),
cmp_rec AS (SELECT DISTINCT obj_id, grp FROM cmp),
iri_hit AS (
    SELECT DISTINCT v.obj_id, v.field_key FROM v JOIN cmpn c ON c.obj_id = v.obj_id AND c.grp = v.grp AND c.iri = v.val
    WHERE v.is_iri
),
txt_hit AS (
    SELECT v.obj_id, v.field_key, bool_or(c.is_ref) AS on_ref
    FROM v JOIN cmpn c ON c.obj_id = v.obj_id AND c.grp = v.grp
    WHERE v.is_content AND NOT v.is_iri AND length(c.norm) >= 3
      AND (c.norm = v.norm OR contains(c.norm, v.norm)
           OR (v.grp NOT IN ('relation', 'provenance') AND contains(v.norm, c.norm)))
    GROUP BY v.obj_id, v.field_key
),
wer_role AS (
    SELECT obj_id, lower(trim(unnest(regexp_extract_all(val, '\(([^()]*[[:alpha:]][^()]*)\)', 1)))) AS role
    FROM v WHERE field_key = 'flex_mus_neu_110' AND is_content
),
creator_txt AS (
    SELECT obj_id, lower(label) AS txt FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('creator', 'contributor') AND label IS NOT NULL
),
wer_role_rec AS (
    SELECT w.obj_id, bool_and(c.obj_id IS NULL) AS role_missing
    FROM (SELECT DISTINCT obj_id, role FROM wer_role) w
    LEFT JOIN creator_txt c ON c.obj_id = w.obj_id AND contains(c.txt, w.role)
    GROUP BY w.obj_id
),
rec AS (
    SELECT o.sector::VARCHAR AS sector, v.obj_id, v.field_key, any_value(fn.field_name) AS field_name, any_value(v.grp) AS grp,
           count(*) FILTER (WHERE v.is_content) AS n_content, count(*) FILTER (WHERE v.is_iri) AS n_iri
    FROM v JOIN (SELECT obj_id, sector FROM objects) o USING (obj_id) JOIN fnames fn USING (field_key)
    GROUP BY o.sector, v.obj_id, v.field_key
),
cls AS (
    SELECT r.*,
           CASE WHEN i.obj_id IS NOT NULL OR t.on_ref THEN 'b'
                WHEN t.obj_id IS NOT NULL THEN 'c'
                WHEN c.obj_id IS NOT NULL THEN 'x'
                ELSE 'd' END AS cat,
           CASE WHEN r.field_key = 'flex_mus_neu_110' THEN coalesce(w.role_missing, false) END AS wer_role_missing,
           CASE WHEN r.field_key = 'flex_mus_neu_110' THEN w.obj_id IS NOT NULL END AS wer_has_role
    FROM rec r
    LEFT JOIN iri_hit i ON i.obj_id = r.obj_id AND i.field_key = r.field_key
    LEFT JOIN txt_hit t ON t.obj_id = r.obj_id AND t.field_key = r.field_key
    LEFT JOIN cmp_rec c ON c.obj_id = r.obj_id AND c.grp = r.grp
    LEFT JOIN wer_role_rec w ON w.obj_id = r.obj_id
),
agg AS (
    SELECT field_key, any_value(field_name) AS field_name, any_value(grp) AS grp, sector,
           count(*) AS a_records,
           count(*) FILTER (WHERE cat = 'b') AS b_linked_same,
           count(*) FILTER (WHERE cat = 'c') AS c_text_same,
           count(*) FILTER (WHERE cat = 'x') AS x_edm_other,
           count(*) FILTER (WHERE cat = 'd') AS d_edm_none,
           sum(n_content) AS n_view_values, sum(n_iri) AS n_view_iri,
           count(*) FILTER (WHERE wer_has_role) AS wer_records_with_role,
           count(*) FILTER (WHERE wer_role_missing) AS wer_role_not_in_creator,
           list(obj_id ORDER BY hash(obj_id)) FILTER (WHERE cat = 'd')[1:3] AS d_samples
    FROM cls GROUP BY GROUPING SETS ((field_key, sector), (field_key))
)
SELECT field_key, field_name, grp AS compared_with_group, a.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = a.sector), 'All') AS sector_label,
       a_records, b_linked_same, round(100.0 * b_linked_same / a_records, 2) AS pct_b,
       c_text_same, round(100.0 * c_text_same / a_records, 2) AS pct_c,
       x_edm_other, round(100.0 * x_edm_other / a_records, 2) AS pct_x,
       d_edm_none, round(100.0 * d_edm_none / a_records, 2) AS pct_d,
       n_view_values, n_view_iri, round(100.0 * n_view_iri / nullif(n_view_values, 0), 2) AS pct_view_iri,
       CASE WHEN field_key = 'flex_mus_neu_110' THEN wer_records_with_role END AS wer_records_with_role,
       CASE WHEN field_key = 'flex_mus_neu_110' THEN wer_role_not_in_creator END AS wer_role_not_in_creator,
       array_to_string(d_samples, ' ') AS d_samples
FROM agg a
ORDER BY grp, field_key, a.sector::BIGINT NULLS FIRST;
