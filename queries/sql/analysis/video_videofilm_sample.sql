-- video_videofilm_sample: a sample of video records (mt005) typed "Videofilm": all 24 s4 records ("Videofilm (visuelles
-- Werk)", LVR) and 25 of the 325 s6 records (Theatermuseum Düsseldorf: 20 of 279 from one provider entry, 5 of 46 from
-- the other), to decide whether "Videofilm" names a Work or a carrier.
-- Deterministic: ordered by md5(obj_id || '20261126') within each provider. Columns kind and comment are left empty
-- to fill by hand.
WITH typed AS (
    SELECT DISTINCT s.obj_id, s.sector, s.label AS dc_type
    FROM statements s
    JOIN objects o ON o.obj_id = s.obj_id AND o.sector = s.sector
    WHERE s.sector IN (4, 6) AND o.mediatype = 5
      AND s.class = 'ProvidedCHO' AND s.property = 'dcType' AND s.label LIKE 'Videofilm%'
),
fields AS (
    SELECT t.obj_id, t.sector, t.dc_type,
           max(CASE WHEN s.class = 'ProvidedCHO' AND s.property = 'title' THEN s.label END) AS title,
           left(max(CASE WHEN s.class = 'ProvidedCHO' AND s.property = 'description' THEN s.label END), 400) AS description,
           max(CASE WHEN s.class = 'ProvidedCHO' AND s.property = 'extent' THEN s.label END) AS extent,
           max(CASE WHEN s.class = 'ProvidedCHO' AND s.property IN ('created', 'issued', 'date') THEN s.label END) AS date,
           string_agg(DISTINCT CASE WHEN s.class = 'ProvidedCHO' AND s.property = 'hasType' THEN s.label END, ' | ')
               AS has_type,
           max(CASE WHEN s.class = 'Aggregation' AND s.property = 'dataProvider'
                     AND s.value_kind = 'literal' THEN s.label END) AS data_provider
    FROM typed t
    JOIN statements s ON s.obj_id = t.obj_id AND s.sector = t.sector
    GROUP BY t.obj_id, t.sector, t.dc_type
),
ranked AS (
    SELECT *,
           row_number() OVER (PARTITION BY sector, data_provider ORDER BY md5(obj_id || '20261126')) AS rank_in_provider
    FROM fields
)
SELECT sector, dc_type, data_provider, obj_id,
       'https://www.deutsche-digitale-bibliothek.de/item/' || obj_id AS ddb_url,
       title, description, extent, date, has_type,
       '' AS kind, '' AS comment
FROM ranked
WHERE sector = 4
   OR (data_provider = 'Theatermuseum der Landeshauptstadt Düsseldorf' AND rank_in_provider <= 20)
   OR (data_provider <> 'Theatermuseum der Landeshauptstadt Düsseldorf' AND sector = 6 AND rank_in_provider <= 5)
ORDER BY sector, data_provider, rank_in_provider
