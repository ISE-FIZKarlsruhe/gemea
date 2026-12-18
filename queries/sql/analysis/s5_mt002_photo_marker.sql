-- Sector 5 image records (mediatype 2): does the record describe a photograph, whatever its dc:type?
-- Marker: a ProvidedCHO creator, contributor, date or description literal naming the photographic
-- act ("Fotografische Aufnahme", "Fotograf", "Aufnahme", "Negativ", "Diapositiv", "photograph").
-- In the Deutsche Fotothek data dc:type names the object shown (Wohnhaus, Druck, Zeichnung) and
-- the date and contributor carry "(Fotografische Aufnahme)", e.g. 222OAD7H5WKZHV2S7VQ6EWQRAYSNZ2I7.
-- One row per dc:type keyword class (rule as in s5_mt002_dctype_profile.sql) × marker yes/no.
WITH r AS (SELECT obj_id FROM objects WHERE sector = 5 AND mediatype = 2),
marked AS (
    SELECT DISTINCT obj_id FROM statements
    WHERE sector = 5 AND class = 'ProvidedCHO'
      AND property IN ('creator', 'contributor', 'date', 'created', 'description')
      AND regexp_matches(lower(label), 'fotografische aufnahme|fotograf|photograph|aufnahme|negativ|diapositiv')
),
t AS (
    SELECT DISTINCT obj_id, trim(label) AS dctype
    FROM statements
    WHERE sector = 5 AND class = 'ProvidedCHO' AND property = 'dcType'
),
c AS (
    SELECT r.obj_id,
        CASE
            WHEN t.dctype IS NULL THEN 'no dc:type'
            WHEN regexp_matches(lower(t.dctype), 'foto|photo|dia$|dia |diapositiv|negativ|kontaktbogen|abzug|lichtbild|glasplatte|aufnahme') THEN 'photograph'
            WHEN regexp_matches(lower(t.dctype), 'postkarte|ansichtskarte') THEN 'postcard'
            WHEN regexp_matches(lower(t.dctype), 'zeichnung|druck|grafik|graphik|gemälde|malerei|aquarell|radierung|stich|lithogra|holzschnitt|plakat|karte|plan') THEN 'non-photographic image'
            ELSE 'other (subject type or unclear)'
        END AS keyword_class
    FROM r LEFT JOIN t USING (obj_id)
),
per_rec AS (
    -- one class per record: photograph wins, then postcard, non-photographic image, other
    SELECT obj_id,
        CASE
            WHEN list_contains(list(keyword_class), 'photograph') THEN 'photograph'
            WHEN list_contains(list(keyword_class), 'postcard') THEN 'postcard'
            WHEN list_contains(list(keyword_class), 'non-photographic image') THEN 'non-photographic image'
            WHEN list_contains(list(keyword_class), 'other (subject type or unclear)') THEN 'other (subject type or unclear)'
            ELSE 'no dc:type'
        END AS keyword_class
    FROM c GROUP BY obj_id
),
total AS (SELECT count(*) AS n FROM r)
SELECT
    p.keyword_class,
    (m.obj_id IS NOT NULL) AS photo_marker,
    count(*) AS records,
    round(100.0 * count(*) / any_value(total.n), 2) AS pct_of_s5_mt002
FROM per_rec p
LEFT JOIN marked m USING (obj_id)
CROSS JOIN total
GROUP BY p.keyword_class, photo_marker
ORDER BY records DESC;
