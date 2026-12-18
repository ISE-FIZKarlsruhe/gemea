-- providers: providers per sector with object counts, name, ISIL and aggregator.
WITH info AS (
    SELECT sector, provider_id,
           any_value(value) FILTER (WHERE json_path = 'provider-info.provider-name') AS provider_name,
           any_value(value) FILTER (WHERE json_path = 'provider-info.provider-isil') AS isil,
           any_value(value) FILTER (WHERE json_path = 'provider-info.provider-ddb-id') AS ddb_id,
           any_value(value) FILTER (WHERE json_path LIKE 'provider-info.provider-parents.parents[].aggregator') AS aggregator
    FROM providers
    GROUP BY ALL
)
SELECT o.sector, o.provider_id, i.provider_name, i.isil, i.ddb_id, i.aggregator,
       count(*) AS n_objects
FROM objects o
LEFT JOIN info i ON i.sector = o.sector AND i.provider_id = o.provider_id
GROUP BY ALL
ORDER BY o.sector, n_objects DESC
