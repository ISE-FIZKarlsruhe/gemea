-- providers_per_sector: number of providers per DDB sector, with objects, the largest provider's share,
-- and how many providers hold 90 % of the sector's objects; sector 0 = all sectors
-- (a provider in several sectors counts once there). Per-provider list: providers.sql.
WITH per_provider AS (
    SELECT sector::INTEGER AS sector, provider_id, count(*) AS n_objects
    FROM objects
    GROUP BY ALL
),
ranked AS (
    SELECT *,
           sum(n_objects) OVER (PARTITION BY sector ORDER BY n_objects DESC, provider_id
                                ROWS UNBOUNDED PRECEDING) AS cum_objects,
           sum(n_objects) OVER (PARTITION BY sector) AS sector_objects
    FROM per_provider
),
by_sector AS (
    SELECT sector,
           count(*) AS n_providers,
           sum(n_objects) AS n_objects,
           max(n_objects) AS max_provider_objects,
           round(100.0 * max(n_objects) / sum(n_objects), 1) AS top_provider_pct,
           count(*) FILTER (WHERE cum_objects - n_objects < 0.9 * sector_objects) AS providers_for_90pct,
           median(n_objects) AS median_provider_objects
    FROM ranked
    GROUP BY sector
),
total AS (
    SELECT 0 AS sector,
           count(DISTINCT provider_id) AS n_providers,
           count(*) AS n_objects,
           NULL::BIGINT AS max_provider_objects,
           NULL::DOUBLE AS top_provider_pct,
           NULL::BIGINT AS providers_for_90pct,
           NULL::DOUBLE AS median_provider_objects
    FROM objects
)
SELECT b.sector, coalesce(l.sector_label, 'All sectors') AS sector_label, l.sector_label_de,
       b.n_providers, b.n_objects, b.max_provider_objects, b.top_provider_pct,
       b.providers_for_90pct, b.median_provider_objects
FROM (SELECT * FROM by_sector UNION ALL SELECT * FROM total) b
LEFT JOIN sector_labels l ON l.sector::INTEGER = b.sector
ORDER BY b.sector
