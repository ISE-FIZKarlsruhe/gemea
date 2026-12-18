-- s3_hastype_labels: every edm:hasType label of Monument Preservation (sector 3) records, all media types, for the
-- mocho cls-D50 lookup. Run with --root data/analysis.
-- hasType = ProvidedCHO statements with cortex key 'hasType' (Event hasType = event types, not counted); label trimmed,
-- case kept. One extra row '(no hasType)' counts the sector-3 records without one.
-- Per label: records; records per media type (mediatype_label, by frequency); records with an htype; the most frequent
-- ProvidedCHO dcType label among these records (comparison only); the most frequent hasType target_uri with the number
-- of distinct IRIs; pct_s3 = records / all sector-3 records (a record with two labels counts under both).
WITH s3 AS (SELECT obj_id, mediatype, hierarchy_type FROM objects WHERE sector = 3),
ht AS (
    SELECT obj_id, trim(label) AS label, target_uri
    FROM statements WHERE sector = 3 AND class = 'ProvidedCHO' AND property = 'hasType' AND nullif(trim(label), '') IS NOT NULL
),
rec AS (
    SELECT DISTINCT coalesce(h.label, '(no hasType)') AS label, s.obj_id, s.mediatype, s.hierarchy_type
    FROM s3 s LEFT JOIN (SELECT DISTINCT obj_id, label FROM ht) h USING (obj_id)
),
base AS (
    SELECT label, count(*) AS n_records, count(*) FILTER (WHERE hierarchy_type IS NOT NULL) AS n_with_htype
    FROM rec GROUP BY label
),
mt AS (
    SELECT label, string_agg(coalesce(l.mediatype_label, 'none') || ' ' || n, '; ' ORDER BY n DESC) AS mediatypes
    FROM (SELECT label, mediatype, count(*) AS n FROM rec GROUP BY ALL) x
    LEFT JOIN mediatype_labels l USING (mediatype)
    GROUP BY label
),
dct AS (
    SELECT label, arg_max(dctype, n) AS top_dctype, max(n) AS top_dctype_n
    FROM (SELECT r.label, trim(d.label) AS dctype, count(DISTINCT r.obj_id) AS n
          FROM rec r JOIN statements d ON d.obj_id = r.obj_id
          WHERE d.sector = 3 AND d.class = 'ProvidedCHO' AND d.property = 'dcType' AND nullif(trim(d.label), '') IS NOT NULL
          GROUP BY ALL)
    GROUP BY label
),
iri AS (
    SELECT label, arg_max(target_uri, n) AS top_iri, max(n) AS top_iri_n, count(*) AS n_iris
    FROM (SELECT label, target_uri, count(DISTINCT obj_id) AS n FROM ht WHERE target_uri IS NOT NULL GROUP BY ALL)
    GROUP BY label
)
SELECT b.label, b.n_records, round(100.0 * b.n_records / (SELECT count(*) FROM s3), 2) AS pct_s3,
       t.mediatypes, b.n_with_htype, d.top_dctype, d.top_dctype_n, i.top_iri, i.top_iri_n, i.n_iris
FROM base b
LEFT JOIN mt t USING (label)
LEFT JOIN dct d USING (label)
LEFT JOIN iri i USING (label)
ORDER BY b.n_records DESC, b.label;
