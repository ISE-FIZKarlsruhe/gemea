-- edm:ProvidedCHOs".
-- Reads the step-1 survey CSV (hastype_survey_20261208.csv, sector x media type) and sums it per sector: records, records
-- with hasType, with an external IRI (node_ext: GND, AAT, Wikidata, vocnet ...), with an internal Concept node only,
-- and the remainder (literal only or no hasType). Run from the gemea root with run_queries.py --sql or --only.
SELECT sector,
       sum(n_records) AS n_records,
       sum(n_with_hastype) AS n_with_hastype,
       sum(n_with_ext_iri) AS n_with_ext_iri,
       sum(n_internal_only) AS n_internal_only,
       round(100.0 * sum(n_with_hastype) / sum(n_records), 1) AS pct_with_hastype,
       round(100.0 * sum(n_with_ext_iri) / sum(n_records), 1) AS pct_ext_iri,
       round(100.0 * sum(n_internal_only) / sum(n_records), 1) AS pct_internal_only
FROM read_csv_auto('data/processed/analysis/hastype_survey_20261208.csv')
GROUP BY sector
ORDER BY sector;
