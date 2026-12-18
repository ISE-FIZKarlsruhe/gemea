-- resource_and_text_values: values that carry both a resource (target_uri) and their own text (cortex '$'), per class,
-- property and sector, and how many of them point to no node of the record, for sprint draft 42 (keep both as two
-- values). Run with --root data/analysis.
-- Limit of the Parquet: statements.label holds '$', but for a reference to a node of the record without '$' it holds
-- the node's prefLabel (extract_statements.py statement_row). So own text is certain only where it cannot come from a
-- node:
--   own_text_no_node  value_kind ext_uri or dangling_id with a label: the text is '$' (no node to borrow from);
--                     these are the values that point to no node of the record (split in n_ext_uri / n_dangling_id)
--   own_text_node     value_kind node_ext / node_int whose label is none of the target node's prefLabels: '$' as well
--   ambiguous_node    node_ext / node_int whose label equals a prefLabel of the target node: '$' identical to the
--                     prefLabel, or no '$' at all (cannot be told apart in the Parquet)
-- n_with_resource = all values with a target_uri (with or without text), for scale.
-- sector is grouped as text: as BIGINT, DuckDB's perfect-hash aggregate fails on GROUPING SETS (2026-12-12).
WITH ref AS (
    SELECT sector::VARCHAR AS sector, obj_id, class, property, value_kind, target_uri, label
    FROM statements WHERE target_uri IS NOT NULL
),
pl AS (
    SELECT DISTINCT obj_id, node_uri, label FROM statements
    WHERE property = 'prefLabel' AND label IS NOT NULL
),
flag AS (
    SELECT r.sector, r.class, r.property, r.value_kind,
           nullif(trim(r.label), '') IS NOT NULL AS has_label,
           p.label IS NOT NULL AS label_is_target_preflabel
    FROM ref r
    LEFT JOIN pl p ON p.obj_id = r.obj_id AND p.node_uri = r.target_uri AND p.label = r.label
),
agg AS (
    SELECT sector, class, property,
           count(*) AS n_with_resource,
           count(*) FILTER (WHERE has_label AND value_kind IN ('ext_uri', 'dangling_id')) AS own_text_no_node,
           count(*) FILTER (WHERE has_label AND value_kind = 'ext_uri') AS n_ext_uri,
           count(*) FILTER (WHERE has_label AND value_kind = 'dangling_id') AS n_dangling_id,
           count(*) FILTER (WHERE has_label AND value_kind IN ('node_ext', 'node_int') AND NOT label_is_target_preflabel) AS own_text_node,
           count(*) FILTER (WHERE has_label AND value_kind IN ('node_ext', 'node_int') AND label_is_target_preflabel) AS ambiguous_node
    FROM flag GROUP BY GROUPING SETS ((sector, class, property), (class, property))
)
SELECT a.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = a.sector), 'All') AS sector_label,
       class, property, n_with_resource,
       own_text_no_node + own_text_node AS n_own_text_certain,
       own_text_no_node, n_ext_uri, n_dangling_id, own_text_node, ambiguous_node
FROM agg a
WHERE own_text_no_node + own_text_node + ambiguous_node > 0
ORDER BY a.sector::BIGINT NULLS FIRST, n_own_text_certain DESC, class, property;
