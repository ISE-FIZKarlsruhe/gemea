-- unmatched_ns: URI bases not covered by _PREFIXES or _EXTRA_PREFIXES, EDM and non-EDM blocks together.
-- Candidates for _EXTRA_PREFIXES in scripts/analysis/extract_statements.py.
SELECT uri_base, source, count(*) AS n_values, count(DISTINCT obj_id) AS n_objects, any_value(example) AS example
FROM (
    SELECT uri_base, 'edm' AS source, obj_id, target_uri AS example
    FROM statements WHERE uri_base IS NOT NULL AND target_ns IS NULL
    UNION ALL
    SELECT uri_base, block AS source, obj_id, value AS example
    FROM record_fields WHERE uri_base IS NOT NULL AND target_ns IS NULL
)
GROUP BY ALL
ORDER BY n_values DESC
