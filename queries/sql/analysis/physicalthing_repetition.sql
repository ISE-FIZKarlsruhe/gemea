-- physicalthing_repetition: how often the same edm:PhysicalThing ancestor node (same `about`) is repeated across
-- cortex records, per sector × hierarchy type: occurrences, distinct nodes, records carrying them, mean and max
-- copies per node, and how many nodes have copies that disagree in title or hierarchyPosition.
WITH occ AS (
    SELECT sector, obj_id, node_uri,
           any_value(label) FILTER (WHERE property = 'hierarchyType') AS hierarchy_type,
           any_value(label) FILTER (WHERE property = 'title') AS title,
           any_value(label) FILTER (WHERE property = 'hierarchyPosition') AS position
    FROM statements
    WHERE class = 'PhysicalThing'
    GROUP BY ALL
),
per_node AS (
    SELECT sector, node_uri, any_value(hierarchy_type) AS hierarchy_type,
           count(*) AS copies,
           count(DISTINCT title) AS n_titles,
           count(DISTINCT position) AS n_positions
    FROM occ
    GROUP BY ALL
)
SELECT sector, hierarchy_type,
       sum(copies) AS occurrences,
       count(*) AS distinct_nodes,
       round(avg(copies), 1) AS mean_copies_per_node,
       max(copies) AS max_copies_per_node,
       count(*) FILTER (WHERE copies = 1) AS nodes_in_one_record,
       count(*) FILTER (WHERE n_titles > 1) AS nodes_with_differing_titles,
       count(*) FILTER (WHERE n_positions > 1) AS nodes_with_differing_positions
FROM per_node
GROUP BY ALL
ORDER BY sector, occurrences DESC
