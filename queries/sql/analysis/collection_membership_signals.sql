-- collection_membership_signals: where the DDB data records that an object belongs to a collection, per sector,
-- for the ArCo CQ "Which objects belong to collection C?". Run with --root data/analysis.
-- Signals (a record can carry several):
--   portal_sammlung    record_fields field flex_mus_neu_450 "Sammlung" (portal view, a collection name)
--   portal_bestand     record_fields field flex_arch_001 "Bestand" (portal view, archival fonds name)
--   ispartof_literal   ProvidedCHO isPartOf as text (collection or series name)
--   hierarchy_ancestor a PhysicalThing ancestor node with a hierarchyType (the record sits in a provider tree:
--                      archival classification, series, volume; value = ancestor node). htype_030 Fonds,
--                      htype_036 Fonds Series and htype_037 Fonds Classification never occur, so the fonds is
--                      visible only as the portal field "Bestand".
--   dataset_label      objects.dataset_label (the provider's delivery dataset; a name, often but not always a collection)
-- Per sector (0 = all): records, share of the sector, distinct values, one example obj_id and value (hash-picked).
-- Written as one GROUPING SETS aggregate and scalar lookups: two aggregates over one CTE, or a join of the unioned
-- rows on sector, hit a DuckDB internal statistics error (2026-12-07).
WITH sig AS (
    SELECT r.obj_id,
           CASE r.field_key WHEN 'flex_mus_neu_450' THEN 'portal_sammlung' ELSE 'portal_bestand' END AS signal,
           r.value AS val
    FROM record_fields r
    WHERE r.field_key IN ('flex_mus_neu_450', 'flex_arch_001') AND r.value IS NOT NULL
    UNION ALL
    SELECT obj_id, 'ispartof_literal', label FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'isPartOf' AND value_kind = 'literal'
    UNION ALL
    SELECT obj_id, 'hierarchy_ancestor', node_uri FROM statements
    WHERE class = 'PhysicalThing' AND property = 'hierarchyType'
),
multi AS (
    SELECT coalesce(o.sector, 0)::BIGINT AS sector, s.signal,
           count(DISTINCT s.obj_id) AS n_records,
           count(DISTINCT s.val) AS n_distinct_values,
           arg_min(s.obj_id, hash(s.obj_id)) AS example_obj_id,
           arg_min(s.val, hash(s.obj_id)) AS example_value
    FROM sig s JOIN objects o USING (obj_id)
    GROUP BY GROUPING SETS ((o.sector, s.signal), (s.signal))
),
dataset AS (
    -- one dataset_label per object, so no DISTINCT on obj_id is needed
    SELECT coalesce(sector, 0)::BIGINT AS sector, 'dataset_label' AS signal,
           count(*) AS n_records, count(DISTINCT dataset_label) AS n_distinct_values,
           arg_min(obj_id, hash(obj_id)) AS example_obj_id, arg_min(dataset_label, hash(obj_id)) AS example_value
    FROM objects WHERE coalesce(dataset_label, '') <> ''
    GROUP BY GROUPING SETS ((sector), ())
),
agg AS (SELECT * FROM multi UNION ALL SELECT * FROM dataset),
sector_n AS (SELECT sector::BIGINT AS sector, count(*) AS n_sector FROM objects GROUP BY sector),
labelled AS (
    SELECT a.*,
           coalesce((SELECT n_sector FROM sector_n n WHERE n.sector = a.sector), (SELECT sum(n_sector) FROM sector_n)) AS n_sector,
           coalesce((SELECT sector_label FROM sector_labels l WHERE CAST(l.sector AS BIGINT) = a.sector), 'All') AS sector_label
    FROM agg a
)
SELECT sector, sector_label, signal, n_records, round(100.0 * n_records / n_sector, 3) AS pct_sector,
       n_distinct_values, example_obj_id, left(example_value, 200) AS example_value
FROM labelled
ORDER BY sector, signal;
