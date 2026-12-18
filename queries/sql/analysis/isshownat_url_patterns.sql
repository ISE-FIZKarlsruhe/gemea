-- isshownat_url_patterns: isShownAt URL patterns per sector x source format x host, to classify digitisation
-- coverage once per provider and host.
-- Pattern = the URL path and query with IDs replaced by <id>: URNs (urn:nbn:...), query-parameter values,
-- and path segments that contain a digit or are 20+ characters long (fragments too: /#/detail/<id>).
-- isShownAt values that are not URLs (internal WebResource node IDs without a URL) get '(isShownAt without URL)'.
-- Rows: patterns ranked by n_records within each sector until they reach 95 % of the sector's records,
-- then one remainder row per sector ('(other patterns)'; n_patterns = patterns folded in). Records without isShownAt get the pattern '(no isShownAt)'.
-- Second signal: isShownBy host of the same records (top host, share of IIIF-style URLs: '/iiif/' or '/full/').
-- faust1808 lists any of the three Faust 1808 test records that land on the row.
-- (full / preview / unknown). Run with --root data/analysis.
WITH agg_url AS (
    SELECT obj_id,
           min(target_uri) FILTER (WHERE property = 'isShownAt') AS shown_at,
           min(target_uri) FILTER (WHERE property = 'isShownBy') AS shown_by
    FROM statements
    WHERE class = 'Aggregation' AND property IN ('isShownAt', 'isShownBy')
    GROUP BY obj_id
),
rec AS (
    SELECT o.obj_id, o.sector, o.source_record_type, o.provider_id, a.shown_at, a.shown_by,
           lower(regexp_extract(a.shown_at, '^[a-zA-Z]+://([^/?#]+)', 1)) AS host,
           regexp_replace(a.shown_at, '^[a-zA-Z]+://[^/?#]+', '') AS raw_path,
           lower(regexp_extract(a.shown_by, '^[a-zA-Z]+://([^/?#]+)', 1)) AS by_host,
           (a.shown_by ILIKE '%/iiif/%' OR a.shown_by LIKE '%/full/%') AS by_iiif
    FROM objects o LEFT JOIN agg_url a USING (obj_id)
),
pat AS (
    SELECT *,
           CASE
               WHEN shown_at IS NULL THEN '(no isShownAt)'
               WHEN NOT regexp_matches(shown_at, '^[a-zA-Z]+://') THEN '(isShownAt without URL)'
               ELSE coalesce(nullif(
                   regexp_replace(
                   regexp_replace(
                   regexp_replace(
                   regexp_replace(raw_path,
                   '(?i)urn:nbn:[^/?&#]+', 'urn:nbn:<id>', 'g'),
                   '=[^&#]*', '=<id>', 'g'),
                   '/[^/?#<]*[0-9][^/?#]*', '/<id>', 'g'),
                   '/[^/?#<]{20,}', '/<id>', 'g'), ''), '/')
           END AS pattern
    FROM rec
),
grp AS (
    SELECT sector, source_record_type, coalesce(host, '') AS host, pattern,
           count(*) AS n_records,
           count(DISTINCT provider_id) AS n_providers,
           arg_min(obj_id, hash(obj_id)) AS example_obj_id,
           arg_min(shown_at, hash(obj_id)) AS example_isshownat,
           arg_min(shown_by, hash(obj_id)) AS example_isshownby,
           round(100.0 * count(*) FILTER (WHERE by_iiif) / count(*), 2) AS pct_isshownby_iiif,
           string_agg(obj_id, ' ') FILTER (WHERE obj_id IN ('5ODCM46WL6NHP2ZVX2ELIOJW6R52P554',
               'J3UMIRQHBYCC62DRPSA5AQOVU7535MIE', 'DBIXBKOJNNKJDYAQBE3X7BRI6L4JYCHK')) AS faust1808
    FROM pat
    GROUP BY ALL
),
top_prov AS (
    SELECT sector, source_record_type, coalesce(host, '') AS host, pattern,
           arg_max(provider_id, n) AS top_provider_id, max(n) AS n_top_provider
    FROM (SELECT sector, source_record_type, host, pattern, provider_id, count(*) AS n FROM pat GROUP BY ALL)
    GROUP BY ALL
),
top_by AS (
    SELECT sector, source_record_type, coalesce(host, '') AS host, pattern,
           arg_max(by_host, n) AS top_isshownby_host
    FROM (SELECT sector, source_record_type, host, pattern, by_host, count(*) AS n FROM pat GROUP BY ALL)
    GROUP BY ALL
),
ranked AS (
    SELECT g.*, p.top_provider_id, p.n_top_provider, b.top_isshownby_host,
           row_number() OVER w AS rank_in_sector,
           sum(g.n_records) OVER (PARTITION BY g.sector) AS n_sector,
           sum(g.n_records) OVER (w ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS n_before
    FROM grp g
    JOIN top_prov p USING (sector, source_record_type, host, pattern)
    JOIN top_by b USING (sector, source_record_type, host, pattern)
    WINDOW w AS (PARTITION BY g.sector ORDER BY g.n_records DESC, g.host, g.pattern, g.source_record_type)
),
kept AS (
    SELECT * FROM ranked WHERE coalesce(n_before, 0) < 0.95 * n_sector OR faust1808 IS NOT NULL
)
SELECT * FROM (
    SELECT sector, rank_in_sector, source_record_type, host, pattern, n_records,
           round(100.0 * n_records / n_sector, 3) AS pct_sector,
           round(100.0 * (coalesce(n_before, 0) + n_records) / n_sector, 2) AS cum_pct_sector,
           1 AS n_patterns, n_providers, top_provider_id, n_top_provider, top_isshownby_host, pct_isshownby_iiif,
           example_obj_id, example_isshownat, example_isshownby, faust1808, NULL::VARCHAR AS coverage
    FROM kept
    UNION ALL
    SELECT r.sector, 99999, NULL, NULL, '(other patterns)', sum(r.n_records),
           round(100.0 * sum(r.n_records) / any_value(r.n_sector), 3), 100.0,
           count(*), NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL
    FROM ranked r ANTI JOIN kept k USING (sector, rank_in_sector)
    GROUP BY r.sector
)
ORDER BY sector, rank_in_sector;
