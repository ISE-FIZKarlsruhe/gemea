-- Literal language tags in the DDB source that the transform's guard (utils.py
-- _invalid_bcp47, which rejects only tags containing a space) would let into lang_coll,
-- where transform.py turns them into http://id.loc.gov/vocabulary/iso639-2/<tag> IRIs in
-- graph/lang-title. A tag counts as well-formed if it is 2 or 3 lowercase letters,
-- optionally followed by BCP 47 subtags (e.g. de, ger, de-DE, sr-Latn).
-- Question (gemea #6 `empty language IRI`, hardening part): how many tags would become
-- fake or unsafe LOC IRIs, per sector?
WITH tags AS (
    SELECT
        sector,
        obj_id,
        lang,
        CASE
            WHEN regexp_matches(lang, '^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$') THEN 'well-formed'
            WHEN regexp_matches(lang, '\s') THEN 'contains space (rejected by guard)'
            ELSE 'malformed, passes guard'
        END AS shape
    FROM statements
    WHERE lang IS NOT NULL AND trim(lang) <> ''
)
SELECT
    sector,
    shape,
    count(*) AS statements,
    count(DISTINCT obj_id) AS records,
    count(DISTINCT lang) AS distinct_tags,
    string_agg(DISTINCT lang, ' | ' ORDER BY lang) FILTER (WHERE shape <> 'well-formed') AS tags_if_not_well_formed
FROM tags
GROUP BY sector, shape
ORDER BY sector, shape;
