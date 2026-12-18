-- ddb_url_patterns: DDB's own URLs (deutsche-digitale-bibliothek.de/<segment>/...) in the records, by segment, class
-- and property, as node identifier (`about`) or as value. Shows which DDB namespaces the records already use for
-- entities (item/, organization/, ...) and whether any person/ URL occurs;
-- Run with --root data/analysis or --root data/analysis_goethe_faust.
WITH u AS (
    SELECT class::VARCHAR AS class, property, 'about' AS position, node_uri AS url FROM statements
    WHERE node_uri LIKE '%deutsche-digitale-bibliothek.de/%'
    UNION ALL
    SELECT class::VARCHAR, property, 'value', coalesce(target_uri, label) FROM statements
    WHERE coalesce(target_uri, label) LIKE '%deutsche-digitale-bibliothek.de/%'
)
SELECT regexp_extract(url, 'deutsche-digitale-bibliothek\.de/([a-z]+)/', 1) AS segment, class, property, position,
       count(*) AS n_values, any_value(url) AS example
FROM u GROUP BY ALL ORDER BY segment, n_values DESC
