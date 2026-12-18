-- Shape of every ProvidedCHO dcTermsLanguage value in the DDB source, per sector:
-- a well-formed ISO 639-2 IRI (three lowercase letters after .../iso639-2/), an ISO 639-2
-- IRI with an empty or malformed code, another namespace, or a value that is not an IRI.
-- Question (gemea #6 `empty language IRI`): does the source ever deliver the empty
-- language IRI that the entity view showed as "iso639_2:" for 2223NQMWC7DNLEZC64FABTLPU7AQJ7IW?
-- Caveat: the statements table keeps only non-empty values, so an entry whose resource
-- and literal are both empty is not counted here.
WITH lang AS (
    SELECT
        sector,
        obj_id,
        coalesce(target_uri, label) AS v,
        CASE
            WHEN target_uri IS NULL THEN 'not an IRI (literal only)'
            WHEN regexp_matches(target_uri, '^https?://id\.loc\.gov/vocabulary/iso639-2/[a-z]{3}$')
                THEN 'iso639-2, three-letter code'
            WHEN regexp_matches(target_uri, '^https?://id\.loc\.gov/vocabulary/iso639-2/?$')
                THEN 'iso639-2, empty code'
            WHEN regexp_matches(target_uri, '^https?://id\.loc\.gov/vocabulary/iso639-2/')
                THEN 'iso639-2, malformed code'
            ELSE 'other namespace'
        END AS shape
    FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'dcTermsLanguage'
)
SELECT
    sector,
    shape,
    count(*) AS statements,
    count(DISTINCT obj_id) AS records,
    count(DISTINCT v) AS distinct_values,
    min(v) AS example_value,
    min(obj_id) AS example_obj_id
FROM lang
GROUP BY sector, shape
ORDER BY sector, shape;
