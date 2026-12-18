-- dataset_source_types: how many source schemas (source.description.record.type) each dataset holds, summarised
-- per sector. If every dataset has exactly one, the schema can stay on the dataset (dcterms:type) as well as on
-- the source record (dcterms:conformsTo); otherwise it belongs only on the record.
WITH per_dataset AS (
    SELECT sector, dataset_id, count(DISTINCT source_record_type) AS n_types, count(*) AS n_objects
    FROM objects
    GROUP BY sector, dataset_id
)
SELECT p.sector, s.sector_label, p.n_types,
       count(*)         AS n_datasets,
       sum(p.n_objects) AS n_objects
FROM per_dataset p
LEFT JOIN sector_labels s ON s.sector = p.sector
GROUP BY p.sector, s.sector_label, p.n_types
ORDER BY p.sector, p.n_types
