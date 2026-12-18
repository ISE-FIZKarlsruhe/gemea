-- hastype_image_top_labels: survey step 2 for widening the edm:hasType dispatch beyond audio (cls-D48 open item,
-- step 1 = hastype_survey.sql). IMAGE records (mediatype 2) per
-- sector: the top 25 ProvidedCHO hasType labels (trimmed) by distinct records, with the share of the sector's image
-- records, records with an external IRI target (node_ext) and with an internal Concept node only, the most frequent
-- IRI for the label with its uri_base and record count, the number of distinct IRIs the label maps to, whether any IRI
-- is a vocnet hierarchietyp concept (repeats the htype), and one example obj_id. Run with --root data/analysis.
WITH
o AS (
    SELECT obj_id, sector::INTEGER AS sector FROM objects WHERE mediatype = 2
),
sec AS (
    SELECT sector, count(*) AS n_image_records FROM o GROUP BY sector
),
ht AS (
    SELECT o.sector, s.obj_id, trim(s.label) AS label, s.value_kind, s.target_uri, s.uri_base
    FROM statements s JOIN o USING (obj_id)
    WHERE s.class = 'ProvidedCHO' AND s.property = 'hasType' AND s.label IS NOT NULL AND trim(s.label) <> ''
),
lab AS (
    SELECT sector, label,
           count(DISTINCT obj_id) AS n_records,
           count(DISTINCT obj_id) FILTER (WHERE value_kind = 'node_ext') AS n_with_ext_iri,
           count(DISTINCT target_uri) FILTER (WHERE value_kind = 'node_ext') AS n_distinct_iris,
           bool_or(value_kind = 'node_ext' AND target_uri LIKE 'http://ddb.vocnet.org/hierarchietyp/%') AS htype_iri,
           min(obj_id) AS example_obj_id
    FROM ht GROUP BY sector, label
),
int_only AS (
    SELECT sector, label, count(*) AS n_internal_only
    FROM (SELECT sector, label, obj_id FROM ht GROUP BY ALL
          HAVING bool_or(value_kind = 'node_int') AND NOT bool_or(value_kind = 'node_ext'))
    GROUP BY ALL
),
iri AS (
    SELECT sector, label, target_uri, uri_base, count(DISTINCT obj_id) AS n,
           row_number() OVER (PARTITION BY sector, label ORDER BY count(DISTINCT obj_id) DESC, target_uri) AS rn
    FROM ht WHERE value_kind = 'node_ext' GROUP BY sector, label, target_uri, uri_base
),
ranked AS (
    SELECT *, row_number() OVER (PARTITION BY sector ORDER BY n_records DESC, label) AS rank FROM lab
)
SELECT r.sector, r.rank, r.label, r.n_records,
       round(100.0 * r.n_records / sec.n_image_records, 2) AS pct_of_sector_images,
       sec.n_image_records,
       r.n_with_ext_iri,
       coalesce(io.n_internal_only, 0) AS n_internal_only,
       i.target_uri AS top_iri, i.uri_base AS top_iri_base, i.n AS top_iri_records,
       r.n_distinct_iris, r.htype_iri, r.example_obj_id
FROM ranked r
JOIN sec USING (sector)
LEFT JOIN int_only io ON io.sector = r.sector AND io.label = r.label
LEFT JOIN iri i ON i.sector = r.sector AND i.label = r.label AND i.rn = 1
WHERE r.rank <= 25
ORDER BY r.sector, r.rank;
