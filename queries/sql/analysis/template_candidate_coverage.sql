-- template_candidate_coverage: per sector, how many records carry the field behind each candidate discovery-path
-- template proposed for the mocho CQ set, with the
-- share of the sector's records and the records whose value is a URI vs a literal.
-- Long format: one row per sector × candidate × source × field; sector 0 = all sectors.
-- Sources: 'ddbedm' = statements (DDB-EDM part of the cortex record); 'view' = record_fields block 'view'
-- (portal display/index fields, not DDB-EDM: what the portal shows, not what a DDB-EDM consumer gets).
-- Fields:
--   material     ProvidedCHO.format (values end in "(Material)", "(Technik)", "(Material/Technik)");
--                view Material/Technik (flex_mus_neu_060), Material (flex_arch_013, apd_material)
--   dimensions   ProvidedCHO.extent, all values and those that look like a measurement (cm/mm/m, Höhe, Breite,
--                Durchmesser, Maßstab, "N x N"); view Maße (flex_mus_neu_070, flex_arch_012)
--   extent       view Umfang (flex_bibl_009, flex_arch_011): number of units (pages, sheets, files)
--   identifier   ProvidedCHO.identifier; view Inventarnummer (flex_mus_neu_410), Archivaliensignatur
--                (flex_arch_004), Signatur (flex_arch_031), (Vor-)Signatur (apd_reference_number), URN
--                (flex_bibl_013b), ISBN (flex_bibl_013c), Identifier (flex_bibl_013)
--   record-link  view Verwandtes Objekt/Literatur (flex_mus_neu_330): any value, and values linking to a
--                deutsche-digitale-bibliothek.de page (a record-to-record link); Verwandte Bestände (flex_arch_028);
--                Werkbezug (flex_film_018). DDB-EDM has no dcterms:relation / hasVersion / references on the
--                ProvidedCHO in this layer (property_inventory), so no ddbedm row.
--   object-event ProvidedCHO.hasMet (any Event); Event nodes by LIDO type group: performance (lido00030),
--                exhibition (lido00225), use (lido00011), finding/excavation (lido00002, lido00033),
--                ownership/custody (lido00001, lido00005, lido00227, lido01151, lido01152, lido00010),
--                conservation/restoration (lido00034, lido00402); view Bezug (Ereignis) (flex_mus_neu_250),
--                and its value 'Aufführung' (performance)
--   position     ProvidedCHO.hierarchyType of a component within a publication: Illustration (htype_015),
--                Title page (htype_054), Binding (htype_050), Printers mark (htype_049), Ex Libris (htype_051),
--                Stamp (htype_053), Dedication (htype_029); ProvidedCHO.hierarchyPosition (any)
--   inscription  view Beschriftung (flex_mus_neu_300)
--   movement     no field; view Kultur (flex_mus_neu_370) as the nearest (culture or style, not a movement)
-- uri = DDB-EDM value_kind other than 'literal'; for view fields value_kind = 'uri' or a value with an <a href> link.
WITH sector_records AS (
    SELECT sector, count(*) AS sector_records FROM objects GROUP BY sector
),
cho AS (
    SELECT sector, obj_id, property, value_kind, label, target_uri
    FROM statements
    WHERE class = 'ProvidedCHO'
      AND property IN ('format', 'extent', 'identifier', 'hasMet', 'hierarchyType', 'hierarchyPosition')
),
cho_rows AS (
    SELECT sector, obj_id,
           CASE property
               WHEN 'format' THEN 'material'
               WHEN 'extent' THEN 'dimensions'
               WHEN 'identifier' THEN 'identifier'
               WHEN 'hasMet' THEN 'object-event'
               ELSE 'position'
           END AS candidate,
           'ProvidedCHO.' || property AS field,
           value_kind <> 'literal' AS is_uri
    FROM cho
    WHERE property <> 'hierarchyType'
    UNION ALL
    SELECT sector, obj_id, 'dimensions', 'ProvidedCHO.extent (measurement-like)', value_kind <> 'literal'
    FROM cho
    WHERE property = 'extent'
      AND regexp_matches(label, '(?i)(\d\s*(cm|mm|m)\b|höhe|breite|tiefe|durchmesser|maßstab|\d\s*[x×]\s*\d)')
    UNION ALL
    SELECT sector, obj_id, 'position', 'ProvidedCHO.hierarchyType (component: ' || label || ')', false
    FROM cho
    WHERE property = 'hierarchyType'
      AND label IN ('htype_015', 'htype_054', 'htype_050', 'htype_049', 'htype_051', 'htype_053', 'htype_029')
),
ev AS (
    SELECT sector, obj_id, node_uri, any_value(target_uri) FILTER (WHERE property = 'hasType') AS event_type
    FROM statements
    WHERE class = 'Event'
    GROUP BY ALL
),
ev_rows AS (
    SELECT sector, obj_id, 'object-event' AS candidate,
           'Event.hasType: ' || CASE
               WHEN event_type LIKE '%lido00030' THEN 'performance'
               WHEN event_type LIKE '%lido00225' THEN 'exhibition'
               WHEN event_type LIKE '%lido00011' THEN 'use'
               WHEN event_type LIKE '%lido00002' OR event_type LIKE '%lido00033' THEN 'finding/excavation'
               WHEN event_type LIKE '%lido00001' OR event_type LIKE '%lido00005' OR event_type LIKE '%lido00227'
                    OR event_type LIKE '%lido01151' OR event_type LIKE '%lido01152' OR event_type LIKE '%lido00010'
                    THEN 'ownership/custody'
               WHEN event_type LIKE '%lido00034' OR event_type LIKE '%lido00402' THEN 'conservation/restoration'
           END AS field,
           true AS is_uri
    FROM ev
    WHERE regexp_matches(coalesce(event_type, ''),
                         'lido(00030|00225|00011|00002|00033|00001|00005|00227|01151|01152|00010|00034|00402)$')
),
view_rows AS (
    SELECT sector, obj_id,
           CASE
               WHEN field_key IN ('flex_mus_neu_060', 'flex_arch_013', 'apd_material') THEN 'material'
               WHEN field_key IN ('flex_mus_neu_070', 'flex_arch_012') THEN 'dimensions'
               WHEN field_key IN ('flex_bibl_009', 'flex_arch_011') THEN 'extent'
               WHEN field_key IN ('flex_mus_neu_410', 'flex_arch_004', 'flex_arch_031', 'apd_reference_number',
                                  'flex_bibl_013b', 'flex_bibl_013c', 'flex_bibl_013') THEN 'identifier'
               WHEN field_key IN ('flex_mus_neu_330', 'flex_arch_028', 'flex_film_018') THEN 'record-link'
               WHEN field_key = 'flex_mus_neu_250' THEN 'object-event'
               WHEN field_key = 'flex_mus_neu_300' THEN 'inscription'
               WHEN field_key = 'flex_mus_neu_370' THEN 'movement'
           END AS candidate,
           'view.' || field_key AS field,
           value_kind = 'uri' OR value LIKE '%href=%' AS is_uri
    FROM record_fields
    WHERE block = 'view'
      AND field_key IN ('flex_mus_neu_060', 'flex_arch_013', 'apd_material', 'flex_mus_neu_070', 'flex_arch_012',
                        'flex_bibl_009', 'flex_arch_011', 'flex_mus_neu_410', 'flex_arch_004', 'flex_arch_031',
                        'apd_reference_number', 'flex_bibl_013b', 'flex_bibl_013c', 'flex_bibl_013',
                        'flex_mus_neu_330', 'flex_arch_028', 'flex_film_018', 'flex_mus_neu_250',
                        'flex_mus_neu_300', 'flex_mus_neu_370')
    UNION ALL
    SELECT sector, obj_id, 'record-link', 'view.flex_mus_neu_330 (link to a DDB page)', true
    FROM record_fields
    WHERE block = 'view' AND field_key = 'flex_mus_neu_330'
      AND value LIKE '%deutsche-digitale-bibliothek.de%'
    UNION ALL
    SELECT sector, obj_id, 'object-event', 'view.flex_mus_neu_250 = Aufführung', false
    FROM record_fields
    WHERE block = 'view' AND field_key = 'flex_mus_neu_250' AND value = 'Aufführung'
),
all_rows AS (
    SELECT sector, obj_id, candidate, 'ddbedm' AS source, field, is_uri FROM cho_rows
    UNION ALL
    SELECT sector, obj_id, candidate, 'ddbedm', field, is_uri FROM ev_rows
    UNION ALL
    SELECT sector, obj_id, candidate, 'view', field, is_uri FROM view_rows
),
per_record AS (
    SELECT sector, candidate, source, field, obj_id, bool_or(is_uri) AS any_uri, bool_or(NOT is_uri) AS any_literal
    FROM all_rows
    GROUP BY ALL
),
per_sector AS (
    SELECT sector::INTEGER AS sector, candidate, source, field,
           count(*) AS records,
           count(*) FILTER (WHERE any_uri) AS records_with_uri,
           count(*) FILTER (WHERE any_literal) AS records_with_literal
    FROM per_record
    GROUP BY ALL
),
with_totals AS (
    SELECT * FROM per_sector
    UNION ALL
    SELECT 0, candidate, source, field, sum(records), sum(records_with_uri), sum(records_with_literal)
    FROM per_sector
    GROUP BY ALL
),
denominators AS (
    SELECT sector::INTEGER AS sector, sector_records FROM sector_records
    UNION ALL
    SELECT 0, sum(sector_records) FROM sector_records
)
SELECT w.sector, coalesce(sl.sector_label, 'All sectors') AS sector_label, w.candidate, w.source, w.field,
       w.records, d.sector_records,
       round(100.0 * w.records / d.sector_records, 2) AS pct_of_sector_records,
       w.records_with_uri,
       round(100.0 * w.records_with_uri / w.records, 2) AS pct_uri_of_field_records,
       w.records_with_literal
FROM with_totals w
JOIN denominators d ON d.sector = w.sector
LEFT JOIN sector_labels sl ON sl.sector = w.sector
ORDER BY w.candidate, w.source, w.field, w.sector
