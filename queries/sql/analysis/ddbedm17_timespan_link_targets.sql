-- ddbedm17_timespan_link_targets: DDBEDM-17 "time-span link without node",
-- broken down by target kind (same rule as goethe_faust_ddbedm_errors.sql, DDBEDM-17).
-- part = 'kind': one row per (value_kind, target_class, target_is_http).
-- part = 'ext_uri_target': top 50 target_uri values among ext_uri hits.
WITH hits AS (
    SELECT obj_id, value_kind, target_class, target_uri,
           regexp_matches(target_uri, '^https?://') AS target_is_http
    FROM statements
    WHERE class = 'Event'
      AND property IN ('occuredAt', 'occurredAt')
      AND target_uri IS NOT NULL
      AND target_class IS DISTINCT FROM 'TimeSpan'
),
by_kind AS (
    SELECT 'kind' AS part, value_kind, target_class, target_is_http,
           NULL::VARCHAR AS target_uri,
           count(*) AS links, count(DISTINCT obj_id) AS records,
           min(obj_id) AS example_obj_id,
           arg_min(target_uri, obj_id) AS example_target_uri
    FROM hits
    GROUP BY ALL
),
ext_targets AS (
    SELECT 'ext_uri_target' AS part, value_kind, target_class, target_is_http,
           target_uri,
           count(*) AS links, count(DISTINCT obj_id) AS records,
           min(obj_id) AS example_obj_id,
           target_uri AS example_target_uri
    FROM hits
    WHERE value_kind = 'ext_uri'
    GROUP BY ALL
    ORDER BY links DESC, target_uri
    LIMIT 50
),
total AS (
    SELECT 'total' AS part, NULL::VARCHAR AS value_kind, NULL::VARCHAR AS target_class,
           NULL::BOOLEAN AS target_is_http, NULL::VARCHAR AS target_uri,
           count(*) AS links, count(DISTINCT obj_id) AS records,
           min(obj_id) AS example_obj_id,
           arg_min(target_uri, obj_id) AS example_target_uri
    FROM hits
)
SELECT * FROM total
UNION ALL SELECT * FROM (SELECT * FROM by_kind ORDER BY links DESC)
UNION ALL SELECT * FROM ext_targets;
