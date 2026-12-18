-- dc_agent_value_kinds: how ProvidedCHO contributor and publisher values are given, per sector and in total
-- (sector 0): literal (no resource) or link (node_ext, node_int, ext_uri, dangling_id). The transform writes a
-- link as an IRI object on dc:contributor (fallback) or dc:publisher in graph/mocho, which MOCHO v2.0 types as
-- data properties (cls-D59 amendment); gemea sprint-01 draft 48 (#57) moves IRIs to dcterms:contributor and
-- dcterms:publisher (cls-D56 amendment, 2026-12-14). Contributor links with a LIDO role property are not split
-- out here (they go to the role property, not dc:contributor).
-- The DDB-EDM key for publishers is dcPublisher (2026-12-14: no ProvidedCHO "publisher" value in the corpus);
-- the transform maps dcPublisher in _DDBEDM_EXTRA_PROP only, so graph/mocho writes no dc:publisher today.
-- Run with --root data/analysis.
WITH v AS (
    SELECT sector::INTEGER AS sector, property, value_kind = 'literal' AS is_literal
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('contributor', 'publisher', 'dcPublisher')
)
SELECT sector, property,
       count(*) AS n_values,
       count(*) FILTER (WHERE is_literal) AS n_literal,
       count(*) FILTER (WHERE NOT is_literal) AS n_link,
       round(100.0 * count(*) FILTER (WHERE NOT is_literal) / count(*), 1) AS pct_link
FROM v
GROUP BY GROUPING SETS ((sector, property), (property))
ORDER BY coalesce(sector, 0), property;
