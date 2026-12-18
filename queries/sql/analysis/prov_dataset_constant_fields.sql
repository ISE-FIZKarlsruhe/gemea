-- prov_dataset_constant_fields: how far the per-record PROV-O fields repeat within a dataset, per sector and in total
-- (sector 0). The prov emitter (scripts/transform/emitters.py emit_prov_triples) writes, on every record,
-- prov:wasAttributedTo <xslt:mapping-version>, prov:generatedAtTime ingest-date and dcterms:hasVersion revision-id.
-- If a dataset has one value of a field for all its records, that triple could sit once on the dataset node.
-- Columns: datasets; records; for each field, the datasets with exactly one distinct value and the records in them.
-- Run from the gemea folder.
WITH per_ds AS (
    SELECT sector::INTEGER AS sector, dataset_id,
           count(*) AS records,
           count(DISTINCT mapping_version) AS n_mapping,
           count(DISTINCT ingest_date)     AS n_ingest,
           count(DISTINCT revision_id)     AS n_revision
    FROM objects
    WHERE dataset_id IS NOT NULL
    GROUP BY ALL
), by_sector AS (
    SELECT sector, count(*) AS datasets, sum(records) AS records,
           count(*) FILTER (WHERE n_mapping = 1)  AS ds_one_mapping,
           sum(records) FILTER (WHERE n_mapping = 1)  AS rec_one_mapping,
           count(*) FILTER (WHERE n_ingest = 1)   AS ds_one_ingest,
           sum(records) FILTER (WHERE n_ingest = 1)   AS rec_one_ingest,
           count(*) FILTER (WHERE n_revision = 1) AS ds_one_revision,
           sum(records) FILTER (WHERE n_revision = 1) AS rec_one_revision
    FROM per_ds GROUP BY sector
)
SELECT * FROM by_sector
UNION ALL
SELECT 0, sum(datasets), sum(records), sum(ds_one_mapping), sum(rec_one_mapping), sum(ds_one_ingest),
       sum(rec_one_ingest), sum(ds_one_revision), sum(rec_one_revision)
FROM by_sector
ORDER BY sector;
