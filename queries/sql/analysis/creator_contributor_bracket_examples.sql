-- creator_contributor_bracket_examples: what the bracketed parts in creator / contributor names are, as counted in
-- creator_contributor_literal_share (a bracketed part with a letter in it): per sector and value form (literal or
-- link = node_ext, node_int, ext_uri, name from the linked Agent's prefLabel), the 5 most frequent bracketed parts
-- with their value count and one example (smallest obj_id) with its full name and title.
-- Run with --root data/analysis.
WITH
agent_names AS (
    SELECT obj_id, node_uri, min(label) AS pref_label FROM statements
    WHERE class = 'Agent' AND property = 'prefLabel' GROUP BY ALL
),
v AS (
    SELECT s.sector::INTEGER AS sector, s.obj_id, s.property,
           CASE WHEN s.value_kind = 'literal' THEN 'literal' ELSE 'link' END AS form,
           s.target_uri, coalesce(a.pref_label, s.label) AS name
    FROM statements s LEFT JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')
      AND s.value_kind IN ('literal', 'node_ext', 'node_int', 'ext_uri')
),
parts AS (
    SELECT sector, obj_id, property, form, target_uri, name, trim(p) AS bracket
    FROM (SELECT *, unnest(regexp_extract_all(name, '\(([^()]*[[:alpha:]][^()]*)\)', 1)) AS p FROM v
          WHERE regexp_matches(name, '\([^()]*[[:alpha:]][^()]*\)'))
),
counted AS (
    SELECT sector, form, bracket, count(*) AS n_values, min(obj_id) AS example_obj_id FROM parts GROUP BY ALL
),
top AS (
    SELECT * FROM counted
    QUALIFY row_number() OVER (PARTITION BY sector, form ORDER BY n_values DESC, bracket) <= 5
),
ex AS (
    SELECT p.sector, p.form, p.bracket, p.obj_id, min(p.property) AS property, min(p.name) AS example_name,
           min(p.target_uri) AS example_target
    FROM parts p SEMI JOIN top t ON t.sector = p.sector AND t.form = p.form AND t.bracket = p.bracket
                                AND t.example_obj_id = p.obj_id
    GROUP BY ALL
),
titles AS (
    SELECT s.obj_id, min(s.label) AS title FROM statements s SEMI JOIN top t ON t.example_obj_id = s.obj_id
    WHERE s.class = 'ProvidedCHO' AND s.property = 'title' GROUP BY s.obj_id
)
SELECT t.sector, l.sector_label, t.form, t.bracket, t.n_values, t.example_obj_id, ti.title AS example_title,
       e.property AS example_property, e.example_name, e.example_target,
       'https://www.deutsche-digitale-bibliothek.de/item/' || t.example_obj_id AS ddb_link
FROM top t
LEFT JOIN ex e ON e.sector = t.sector AND e.form = t.form AND e.bracket = t.bracket AND e.obj_id = t.example_obj_id
LEFT JOIN titles ti ON ti.obj_id = t.example_obj_id
LEFT JOIN sector_labels l ON l.sector = t.sector
ORDER BY t.sector, t.form DESC, t.n_values DESC
