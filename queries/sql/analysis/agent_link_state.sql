-- agent_link_state: per sector and path, how many agent values are already linked to the GND and how many are names only.
-- Agent values as in agent_encoding: via = direct (ProvidedCHO creator / contributor / dcPublisher)
-- and via = event (Event P11_had_participant).
-- The two paths encode largely the same agents twice (sector 5: 1,716,070 direct literals vs 1,716,234 event
-- name nodes in agent_encoding_20261125.csv), so never sum across via; read one path at a time.
-- link_state:
--   gnd       = node_ext or ext_uri in the gnd namespace (already linked, nothing to do)
--   name_node = node_int: an agent node with an internal hash id, no external URI (name only)
--   literal   = a plain string value (name only)
--   other     = any other value kind or namespace (e.g. DDB's own edm namespace, dangling ids)
WITH agents AS (
    SELECT sector, obj_id, value_kind, coalesce(target_ns, uri_base) AS ns,
           CASE WHEN class = 'ProvidedCHO' THEN 'direct' ELSE 'event' END AS via
    FROM statements
    WHERE (class = 'ProvidedCHO' AND property IN ('creator', 'contributor', 'dcPublisher'))
       OR (class = 'Event' AND property = 'P11_had_participant')
),
counts AS (
    SELECT sector, via,
           CASE
               WHEN value_kind IN ('node_ext', 'ext_uri') AND ns = 'gnd' THEN 'gnd'
               WHEN value_kind = 'node_int' THEN 'name_node'
               WHEN value_kind = 'literal' THEN 'literal'
               ELSE 'other'
           END AS link_state,
           count(*) AS n_values,
           count(DISTINCT obj_id) AS n_objects
    FROM agents
    GROUP BY 1, 2, 3
)
SELECT sector, via, link_state, n_values, n_objects,
       round(100.0 * n_values / sum(n_values) OVER (PARTITION BY sector, via), 2) AS pct_values_in_path
FROM counts
ORDER BY sector, via, n_values DESC
