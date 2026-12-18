-- rights_top_values: companion to rights_property_by_node; the 8 most frequent rights IRIs per class x property, all
-- sectors. Run with --root data/analysis.
SELECT class, property, target_uri, n_values, n_records FROM (
    SELECT class, property, target_uri, count(*) AS n_values, count(DISTINCT obj_id) AS n_records,
           row_number() OVER (PARTITION BY class, property ORDER BY count(*) DESC) AS rk
    FROM statements WHERE property IN ('edmRights', 'dcTermsRights')
    GROUP BY class, property, target_uri)
WHERE rk <= 8
ORDER BY class, property, n_values DESC;
