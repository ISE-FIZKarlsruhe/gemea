-- Sector 5 image records (mediatype 2) that are neither a photograph by dc:type nor carry the
-- photo marker of s5_mt002_photo_marker.sql: dataset × dc:type with record counts. Shows which
-- providers hold non-photographic originals (e.g. DFF film posters) vs photo libraries whose
-- records lack the marker. A record with two dc:types counts under both.
WITH marked AS (
    SELECT DISTINCT obj_id FROM statements
    WHERE sector = 5 AND class = 'ProvidedCHO'
      AND property IN ('creator', 'contributor', 'date', 'created', 'description')
      AND regexp_matches(lower(label), 'fotografische aufnahme|fotograf|photograph|aufnahme|negativ|diapositiv')
),
t AS (
    SELECT DISTINCT obj_id, trim(label) AS dctype FROM statements
    WHERE sector = 5 AND class = 'ProvidedCHO' AND property = 'dcType'
),
photo_rec AS (
    SELECT DISTINCT obj_id FROM t
    WHERE regexp_matches(lower(dctype), 'foto|photo|dia$|dia |diapositiv|negativ|kontaktbogen|abzug|lichtbild|glasplatte|aufnahme')
)
SELECT o.dataset_label, t.dctype, count(*) AS records
FROM objects o
JOIN t USING (obj_id)
LEFT JOIN marked m USING (obj_id)
LEFT JOIN photo_rec p USING (obj_id)
WHERE o.sector = 5 AND o.mediatype = 2 AND m.obj_id IS NULL AND p.obj_id IS NULL
GROUP BY ALL
ORDER BY records DESC;
