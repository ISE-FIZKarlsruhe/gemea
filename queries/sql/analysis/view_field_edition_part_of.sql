-- view_field_edition_part_of: the portal view fields "Ausgabe" (flex_bibl_005) and "Erschienen in" (flex_bibl_004),
-- one row per field id (sprint-01 draft 51, cls-D69 Ausgabe as edition statement, cls-D71 Erschienen in as part-of).
--   records_written  records with at least one value that is not blank: the expected run stat
--                    records.view_edition.records (flex_bibl_005) and records.view_part_of.records (flex_bibl_004)
--   values_written   distinct (record, value) pairs that are not blank: the expected .values, as long as no two
--                    distinct values of a record escape to the same literal (values_br = 0 guarantees it)
--   values_rows      value leaves as delivered, repeats included; records_any = records with any value leaf
--   values_blank     whitespace-only values (skipped by the transform; "" and null are not in the layer)
--   values_uri       values starting with a URI scheme (written as plain literals all the same)
--   values_br        values with an HTML line break, which the transform's literal escaping turns into \n
--   values_outer_ws  values with leading or trailing whitespace (written as delivered)
--   values_quote_bs  values with a double quote or a backslash (escaped in the literal)
-- "Blank" follows Python's str.strip(): the character class below is the set str.isspace() accepts.
-- Run with --root data/analysis (full corpus) or --root data/analysis_goethe_faust (the run's oracle).
WITH v AS (
    SELECT obj_id, field_key, value, value_kind,
           NOT regexp_matches(value,
               '[^\t\n\x{0B}\f\r \x{1C}-\x{1F}\x{85}\x{A0}\x{1680}\x{2000}-\x{200A}\x{2028}\x{2029}\x{202F}\x{205F}\x{3000}]'
           ) AS blank
    FROM record_fields
    WHERE block = 'view'
      AND field_key IN ('flex_bibl_005', 'flex_bibl_004')
      AND json_path = 'view.item.fields[].field[].value[].content'
)
SELECT field_key,
       count(DISTINCT obj_id) FILTER (WHERE NOT blank)           AS records_written,
       count(DISTINCT (obj_id, value)) FILTER (WHERE NOT blank)  AS values_written,
       count(*)                                                  AS values_rows,
       count(DISTINCT obj_id)                                    AS records_any,
       count(*) FILTER (WHERE blank)                             AS values_blank,
       count(*) FILTER (WHERE value_kind = 'uri')                AS values_uri,
       count(*) FILTER (WHERE regexp_matches(value, '(?i)<br\s*/?\s*>')) AS values_br,
       count(*) FILTER (WHERE value <> trim(value) OR regexp_matches(value, '^\s|\s$')) AS values_outer_ws,
       count(*) FILTER (WHERE contains(value, '"') OR contains(value, '\')) AS values_quote_bs
FROM v
GROUP BY field_key
ORDER BY field_key DESC;
