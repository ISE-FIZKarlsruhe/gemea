-- cortex_typo_key_predicates: do the misspelt cortex keys of CORTEX-01 (occuredAt), CORTEX-03 (dcTermSubject) and
-- CORTEX-09 (dcPublisher) survive into the analysis Parquet, and which predicate IRI does each map to, next to its
-- correctly spelt counterpart (occurredAt, dcTermsSubject, publisher); per sector, class and key, plus all sectors (0).
-- statements.property = the raw cortex JSON key (not normalised); statements.property_iri = _DDBEDM_PROP.get(key)
-- at extraction time (scripts/analysis/extract_statements.py), so keys mapped only in _DDBEDM_EXTRA_PROP (dcPublisher)
-- or skipped by _DDBEDM_SKIP (dcTermSubject) show NULL here. transform_predicate = what the ddbedm passthrough emits
-- today (scripts/transform/emitters.py emit_ddbedm_triples: _DDBEDM_SKIP, then _DDBEDM_PROP, then _DDBEDM_EXTRA_PROP,
-- else DDBEDM_NS + key), hand-copied from scripts/transform/constants.py; re-check it if constants.py changes.
-- Run from the gemea folder with --root data/analysis.
WITH hits AS (
    SELECT sector::INTEGER AS sector, class, property AS json_key, property_iri, obj_id
    FROM statements
    WHERE property IN ('occuredAt', 'occurredAt', 'dcTermSubject', 'dcTermsSubject', 'dcPublisher', 'publisher')
),
per AS (
    SELECT sector, class, json_key, property_iri, count(DISTINCT obj_id) AS n_records, count(*) AS n_statements
    FROM hits GROUP BY ALL
    UNION ALL
    SELECT 0, class, json_key, property_iri, count(DISTINCT obj_id), count(*)
    FROM hits GROUP BY ALL
)
SELECT CASE WHEN json_key IN ('occuredAt', 'occurredAt') THEN 'CORTEX-01 occuredAt typo'
            WHEN json_key IN ('dcTermSubject', 'dcTermsSubject') THEN 'CORTEX-03 dcTermSubject typo'
            ELSE 'CORTEX-09 dcPublisher key' END AS issue,
       CASE WHEN json_key IN ('occuredAt', 'dcTermSubject', 'dcPublisher') THEN 'variant' ELSE 'correct' END AS spelling,
       sector, coalesce(l.sector_label, 'All sectors') AS sector_label, class, json_key, property_iri,
       CASE json_key
            WHEN 'occuredAt'      THEN 'http://www.europeana.eu/schemas/edm/occurredAt'
            WHEN 'occurredAt'     THEN 'http://www.europeana.eu/schemas/edm/occurredAt'
            WHEN 'dcTermSubject'  THEN '(not emitted: _DDBEDM_SKIP)'
            WHEN 'dcTermsSubject' THEN 'http://purl.org/dc/terms/subject'
            WHEN 'dcPublisher'    THEN 'http://purl.org/dc/elements/1.1/publisher'
            WHEN 'publisher'      THEN 'http://purl.org/dc/elements/1.1/publisher' END AS transform_predicate,
       n_records, n_statements
FROM per LEFT JOIN sector_labels l USING (sector)
ORDER BY issue, spelling DESC, sector, class, json_key;
