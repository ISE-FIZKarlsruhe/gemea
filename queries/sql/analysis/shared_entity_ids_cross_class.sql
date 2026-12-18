-- shared_entity_ids_cross_class: entity IDs (node_uri) that occur under more than one of Agent, Place, Concept and
-- TimeSpan (cross_class part of shared_entity_ids_by_class, split off 2026-12-16 to keep the per-class runs small).
-- Per id_form and class combination (e.g. 'Agent+Concept'): IDs, and one example ID. Records holding them are not
-- counted here (that needed the record x node table of all four classes at once, which ran out of disk).
-- Run with --root data/analysis or data/analysis_goethe_faust.
WITH cn AS (
    SELECT DISTINCT class, node_uri FROM statements
    WHERE class IN ('Agent', 'Place', 'Concept', 'TimeSpan') AND node_uri IS NOT NULL
),
per AS (
    SELECT node_uri, string_agg(class, '+' ORDER BY class) AS combo, count(*) AS n_cls,
           CASE WHEN regexp_matches(node_uri, '^[A-Z0-9]{32}$') THEN 'bare32'
                WHEN regexp_matches(node_uri, '^https?://d-nb\.info/gnd') THEN 'gnd_iri'
                WHEN regexp_matches(node_uri, '^https?://') THEN 'other_iri'
                WHEN starts_with(node_uri, '#/') THEN 'pointer'
                ELSE 'other' END AS id_form
    FROM cn GROUP BY node_uri
)
SELECT 'cross_class' AS part, combo AS class, id_form, count(*) AS ids, min(node_uri) AS example_id
FROM per WHERE n_cls > 1
GROUP BY combo, id_form
ORDER BY ids DESC;
