-- goethe_faust_source_formats: records per provider source format (source_record_type), with a short label and
-- the share of all records. replaces the aggregation in
-- goethe-faust/scripts/plot_latex_figs.py (fig1_metadata_format), which reads items-dataframe.parquet.
-- an unknown namespace keeps its URI.
-- Run with --root data/analysis_goethe_faust (also runs on data/analysis).
WITH f AS (
    SELECT coalesce(source_record_type, '(none)') AS source_record_type, count(*) AS n_records
    FROM objects GROUP BY ALL
)
SELECT source_record_type,
       CASE source_record_type
           WHEN 'urn:isbn:1-931666-22-9' THEN 'EAD'
           WHEN 'http://www.loc.gov/MARC21/slim/' THEN 'MARC21'
           WHEN 'http://www.lido-schema.org/' THEN 'LIDO'
           WHEN 'http://www.loc.gov/METS/' THEN 'METS'
           WHEN 'http://purl.org/dc/elements/1.1/' THEN 'DC'
           WHEN 'http://www.europeana.eu/schemas/edm/' THEN 'EDM'
           WHEN 'http://www.rjm.de/denkxweb/denkxml/' THEN 'DenkXweb'
           ELSE source_record_type END AS format_label,
       n_records,
       round(100.0 * n_records / sum(n_records) OVER (), 2) AS pct_records
FROM f
ORDER BY n_records DESC
