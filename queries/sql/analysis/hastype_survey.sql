-- hastype_survey: how far ProvidedCHO edm:hasType could serve as a dispatch input beyond audio (cls-D48 open item,
-- Per sector × mediatype: records, records with hasType, with an
-- external IRI target (node_ext), with an internal Concept node only, distinct labels, and the five most frequent labels
-- with their record counts. Run with --root data/analysis.
WITH
o AS (
    SELECT obj_id, sector::INTEGER AS sector, mediatype FROM objects
),
ht AS (
    SELECT s.obj_id, trim(s.label) AS label, s.value_kind, s.uri_base
    FROM statements s
    WHERE s.class = 'ProvidedCHO' AND s.property = 'hasType' AND s.label IS NOT NULL
),
per_rec AS (
    SELECT obj_id, bool_or(value_kind = 'node_ext') AS has_ext, bool_or(value_kind = 'node_int') AS has_int
    FROM ht GROUP BY obj_id
),
lab AS (
    SELECT o.sector, o.mediatype, ht.label, count(DISTINCT ht.obj_id) AS n
    FROM ht JOIN o USING (obj_id) GROUP BY ALL
),
top5 AS (
    SELECT sector, mediatype,
           string_agg(label || ' (' || n || ')', ' | ' ORDER BY n DESC) AS top_labels,
           any_value(n_labels) AS n_labels
    FROM (SELECT *, row_number() OVER (PARTITION BY sector, mediatype ORDER BY n DESC, label) AS rn,
                 count(*) OVER (PARTITION BY sector, mediatype) AS n_labels FROM lab)
    WHERE rn <= 5 GROUP BY ALL
),
ext AS (
    SELECT o.sector, o.mediatype, string_agg(DISTINCT ht.uri_base, ' | ') AS ext_uri_bases
    FROM ht JOIN o USING (obj_id) WHERE ht.value_kind = 'node_ext' GROUP BY ALL
)
SELECT o.sector, o.mediatype,
       count(*) AS n_records,
       count(p.obj_id) AS n_with_hastype,
       count(*) FILTER (WHERE p.has_ext) AS n_with_ext_iri,
       count(*) FILTER (WHERE p.has_int AND NOT p.has_ext) AS n_internal_only,
       any_value(t.n_labels) AS n_distinct_labels,
       any_value(e.ext_uri_bases) AS ext_uri_bases,
       any_value(t.top_labels) AS top_labels
FROM o
LEFT JOIN per_rec p USING (obj_id)
LEFT JOIN top5 t ON t.sector = o.sector AND t.mediatype = o.mediatype
LEFT JOIN ext e ON e.sector = o.sector AND e.mediatype = o.mediatype
GROUP BY o.sector, o.mediatype
ORDER BY o.sector, o.mediatype;
