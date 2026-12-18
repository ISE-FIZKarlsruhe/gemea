-- providers_by_state_sector: providers and objects per federal state (provider-info.provider-state) x DDB sector.
-- The state is the provider's seat as DDB records it, not its funding body (federal institutions such as
-- the SPK count under Berlin). Providers without a state: '(none)'. One row per state x sector with providers.
WITH state AS (
    SELECT provider_id, any_value(value) AS provider_state
    FROM providers
    WHERE json_path = 'provider-info.provider-state'
    GROUP BY provider_id
),
per_provider AS (
    SELECT sector::INTEGER AS sector, provider_id, count(*) AS n_objects
    FROM objects
    GROUP BY ALL
)
SELECT coalesce(s.provider_state, '(none)') AS provider_state,
       p.sector, l.sector_label, l.sector_label_de,
       count(*) AS n_providers,
       sum(p.n_objects) AS n_objects
FROM per_provider p
LEFT JOIN state s USING (provider_id)
LEFT JOIN sector_labels l ON l.sector::INTEGER = p.sector
GROUP BY ALL
ORDER BY provider_state, p.sector
