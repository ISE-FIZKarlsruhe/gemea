-- s5_audio_content_fields: where could a musical work (a tune, a song) be named in the audio records of
-- sector 5 (Media), mediatype 1 (Audio)? Asked for the Q9 competency questions of PolifoniaCQ and AskCQ
--: dc:type of these records names the carrier only
-- (object_types), so the work would have to be in another field.
-- One row per source × class × field: block 'edm' (statements of every class in the record, by property)
-- or 'view' (portal display fields, by field id and name).
-- records: audio records with at least one value; share: of all sector 5 audio records;
-- values; literal_values and uri_values (URI or node reference); gnd_values: values in the GND namespace.
WITH audio AS (
    SELECT obj_id FROM objects WHERE sector = 5 AND mediatype = 1
),
n_audio AS (SELECT count(*) AS n FROM audio),
edm AS (
    SELECT 'edm' AS block, s.class, s.property AS field, NULL AS field_name,
           count(DISTINCT s.obj_id) AS records,
           count(*) AS field_values,
           count(*) FILTER (WHERE s.value_kind = 'literal') AS literal_values,
           count(*) FILTER (WHERE s.value_kind <> 'literal') AS uri_values,
           count(*) FILTER (WHERE s.target_ns = 'gnd') AS gnd_values
    FROM statements s JOIN audio a USING (obj_id)
    WHERE s.sector = 5
    GROUP BY s.class, s.property
),
view AS (
    SELECT 'view' AS block, NULL AS class, r.field_key AS field,
           string_agg(DISTINCT r.field_name, ' | ' ORDER BY r.field_name) AS field_name,
           count(DISTINCT r.obj_id) AS records,
           count(*) AS field_values,
           count(*) FILTER (WHERE r.value_kind = 'literal') AS literal_values,
           count(*) FILTER (WHERE r.value_kind = 'uri') AS uri_values,
           count(*) FILTER (WHERE r.target_ns = 'gnd') AS gnd_values
    FROM record_fields r JOIN audio a USING (obj_id)
    WHERE r.sector = 5 AND r.block = 'view' AND r.usage = 'display' AND r.field_key IS NOT NULL
    GROUP BY r.field_key
)
SELECT u.block, u.class, u.field, u.field_name, u.records,
       round(u.records / n.n::DOUBLE, 4) AS share_of_audio_records,
       u.field_values, u.literal_values, u.uri_values, u.gnd_values,
       n.n AS audio_records
FROM (SELECT * FROM edm UNION ALL SELECT * FROM view) u, n_audio n
ORDER BY u.block, u.records DESC, u.class, u.field
