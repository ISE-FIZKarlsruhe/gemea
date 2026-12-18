-- video_trailer_kinds: s5 video records (mt005) whose ProvidedCHO dc:type is "Trailer" or "Teaser", grouped by
-- a title heuristic that separates film promotion from other content. Answers how many such records are not a
-- trailer for one film. Kinds, first match wins, matched on the title only:
-- filmanfang, making_of, featurette, festival, poster (Plakat/Poster), series (Staffel, Season n, Episode, Folge n),
-- long (extent > 5 min), film_std (title "<film> (<year>…) - Trailer|Teaser …", hyphen, en dash or none), other.
-- A heuristic, not a judgement: check the titles in titles_non_std before citing a kind.
WITH typed AS (
    SELECT DISTINCT s.obj_id, s.label AS dc_type
    FROM statements s
    JOIN objects o ON o.obj_id = s.obj_id AND o.sector = 5
    WHERE s.sector = 5 AND o.mediatype = 5
      AND s.class = 'ProvidedCHO' AND s.property = 'dcType'
      AND lower(s.label) IN ('trailer', 'teaser')
),
fields AS (
    SELECT t.obj_id, t.dc_type,
           max(CASE WHEN s.class = 'ProvidedCHO' AND s.property = 'title' THEN s.label END) AS title,
           max(CASE WHEN s.class = 'ProvidedCHO' AND s.property = 'extent' THEN s.label END) AS extent,
           max(CASE WHEN s.class = 'Aggregation' AND s.property = 'dataProvider'
                     AND s.value_kind = 'literal' THEN s.label END) AS data_provider
    FROM typed t
    JOIN statements s ON s.obj_id = t.obj_id AND s.sector = 5
    GROUP BY t.obj_id, t.dc_type
),
minutes AS (
    -- extent is "mm:ss min" or "hh:mm:ss"; NULL when it does not parse
    SELECT *,
           CASE WHEN regexp_matches(extent, '^\s*\d+:\d+:\d+')
                THEN TRY_CAST(regexp_extract(extent, '^\s*(\d+):', 1) AS INTEGER) * 60
                     + TRY_CAST(regexp_extract(extent, '^\s*\d+:(\d+):', 1) AS INTEGER)
                ELSE TRY_CAST(regexp_extract(extent, '^\s*(\d+):', 1) AS INTEGER)
           END AS extent_min
    FROM fields
),
kinds AS (
    SELECT *,
           CASE
               WHEN regexp_matches(title, '(?i)filmanfang') THEN 'filmanfang'
               WHEN regexp_matches(title, '(?i)making[ -]?of') THEN 'making_of'
               WHEN regexp_matches(title, '(?i)featurette') THEN 'featurette'
               WHEN regexp_matches(title, '(?i)festival') THEN 'festival'
               WHEN regexp_matches(title, '(?i)plakat|poster') THEN 'poster'
               WHEN regexp_matches(title, '(?i)staffel|season \d|episode|folge \d') THEN 'series'
               WHEN extent_min > 5 THEN 'long'
               WHEN regexp_matches(title, '\(\d{4}[^)]*\)\s*[-–]?\s*\(?(Trailer|Teaser)') THEN 'film_std'
               ELSE 'other'
           END AS kind
    FROM minutes
)
SELECT dc_type, kind,
       count(*) AS n_records,
       count(DISTINCT data_provider) AS n_providers,
       string_agg(DISTINCT data_provider, ' | ') AS providers,
       min(obj_id) AS example_obj_id,
       arg_min(title, obj_id) AS example_title,
       string_agg(title, ' | ' ORDER BY obj_id) FILTER (WHERE kind <> 'film_std') AS titles_non_std
FROM kinds
GROUP BY dc_type, kind
ORDER BY dc_type, n_records DESC
