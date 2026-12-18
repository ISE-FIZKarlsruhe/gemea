-- creator_contributor_literal_share: how ProvidedCHO creator and contributor values are given, per sector and in
-- total (sector 0) and per property (plus "both"): as a plain literal or as a link (node_ext = external URI such as
-- GND, node_int = internal Agent node, ext_uri = a URI with no node), and the form of the name.
--   n_values                 all values (statements)
--   n_literal / pct_literal  literal values
--   n_link / pct_link        node_ext, node_int or ext_uri values
--   n_inverted / pct_inverted_of_literals   literals in inverted form: a comma between two name parts before any
--                            bracket, "Surname, Forename" (also matches "Firm, Place"; a heuristic)
--   n_role_literal / pct_role_of_literals   literals with a bracketed part that has a letter ("(Fotograf)"; parts
--                            with digits only, such as dates, do not count)
--   n_role_link / pct_role_of_links         the same on the name of linked values (the Agent's prefLabel)
-- Run with --root data/analysis.
WITH
agent_names AS (
    SELECT obj_id, node_uri, min(label) AS pref_label FROM statements
    WHERE class = 'Agent' AND property = 'prefLabel' GROUP BY ALL
),
v AS (
    SELECT s.sector::INTEGER AS sector, s.property, s.value_kind = 'literal' AS is_literal,
           s.value_kind IN ('node_ext', 'node_int', 'ext_uri') AS is_link,
           coalesce(a.pref_label, s.label) AS name
    FROM statements s LEFT JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')
),
f AS (
    SELECT sector, property, is_literal, is_link,
           is_literal AND regexp_matches(name, '^[^,()]*[[:alpha:]][^,()]*,\s*[[:alpha:]][^,()]*(\(|$)') AS inverted,
           coalesce(regexp_matches(name, '\([^()]*[[:alpha:]][^()]*\)'), false) AS has_role
    FROM v
),
g AS (
    SELECT sector, property, f.* EXCLUDE (sector, property) FROM f
    UNION ALL SELECT 0, property, f.* EXCLUDE (sector, property) FROM f
    UNION ALL SELECT sector, 'both', f.* EXCLUDE (sector, property) FROM f
    UNION ALL SELECT 0, 'both', f.* EXCLUDE (sector, property) FROM f
),
agg AS (
    SELECT sector, property, count(*) AS n_values,
           count(*) FILTER (WHERE is_literal) AS n_literal, count(*) FILTER (WHERE is_link) AS n_link,
           count(*) FILTER (WHERE inverted) AS n_inverted,
           count(*) FILTER (WHERE is_literal AND has_role) AS n_role_literal,
           count(*) FILTER (WHERE is_link AND has_role) AS n_role_link
    FROM g GROUP BY ALL
)
SELECT a.sector, coalesce(l.sector_label, 'All sectors') AS sector_label, a.property, a.n_values,
       a.n_literal, round(100.0 * a.n_literal / a.n_values, 2) AS pct_literal,
       a.n_link, round(100.0 * a.n_link / a.n_values, 2) AS pct_link,
       a.n_inverted, round(100.0 * a.n_inverted / nullif(a.n_literal, 0), 2) AS pct_inverted_of_literals,
       a.n_role_literal, round(100.0 * a.n_role_literal / nullif(a.n_literal, 0), 2) AS pct_role_of_literals,
       a.n_role_link, round(100.0 * a.n_role_link / nullif(a.n_link, 0), 2) AS pct_role_of_links
FROM agg a LEFT JOIN sector_labels l ON l.sector = a.sector
ORDER BY a.property, a.sector
