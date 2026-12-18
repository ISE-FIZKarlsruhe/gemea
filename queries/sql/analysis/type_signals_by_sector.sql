-- type_signals_by_sector: the three signals the mocho typing dispatch can read from a ProvidedCHO record, per sector:
-- hierarchyType (ProvidedCHO only), media type (objects.mediatype) and dc:type;
-- One row per sector x signal:
--   n_records       all records of the sector
--   n_with_signal   records carrying the signal (hierarchyType: a ProvidedCHO hierarchyType value; media type: a
--                   mediatype code; dc:type: a ProvidedCHO dcType value)
--   top_value, top_label, n_top   the most frequent value among the records (hierarchyType: htype code with its
--                   preferred English label; media type: mtNNN with label; dc:type: the most frequent label)
--   n_uri, n_text_only   dc:type only: records with at least one dcType given as a URI (node_ext or ext_uri) and
--                   records whose dcType values are all text (literal or an internal node); NULL for the others.
-- Space-separated hierarchyType values ("htype_007 htype_020", 8 in the corpus) count under their first code.
-- Run with --root data/analysis.
WITH
recs AS (
    SELECT sector::INTEGER AS sector, obj_id, mediatype FROM objects
),
size AS (
    SELECT sector, count(*) AS n_records FROM recs GROUP BY sector
),
ht AS (
    SELECT DISTINCT sector::INTEGER AS sector, obj_id, split_part(trim(label), ' ', 1) AS value FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'hierarchyType' AND label IS NOT NULL
),
dct AS (
    SELECT sector::INTEGER AS sector, obj_id,
           bool_or(value_kind IN ('node_ext', 'ext_uri')) AS has_uri,
           min(label) AS any_label
    FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'dcType' AND value_kind <> 'dangling_id'
    GROUP BY ALL
),
dct_labels AS (
    SELECT DISTINCT sector::INTEGER AS sector, obj_id, label AS value FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'dcType' AND label IS NOT NULL
),
signal_values AS (
    SELECT 'hierarchyType' AS signal, sector, obj_id, value FROM ht
    UNION ALL
    SELECT 'media type', sector, obj_id, 'mt' || lpad(mediatype::VARCHAR, 3, '0') FROM recs WHERE mediatype IS NOT NULL
    UNION ALL
    SELECT 'dc:type', sector, obj_id, value FROM dct_labels
),
carriers AS (
    SELECT 'hierarchyType' AS signal, sector, count(DISTINCT obj_id) AS n FROM ht GROUP BY sector
    UNION ALL
    SELECT 'media type', sector, count(*) FROM recs WHERE mediatype IS NOT NULL GROUP BY sector
    UNION ALL
    SELECT 'dc:type', sector, count(*) FROM dct GROUP BY sector
),
top AS (
    SELECT signal, sector, value, n FROM (
        SELECT signal, sector, value, count(DISTINCT obj_id) AS n FROM signal_values GROUP BY signal, sector, value)
    QUALIFY row_number() OVER (PARTITION BY signal, sector ORDER BY n DESC, value) = 1
),
dct_split AS (
    SELECT sector, count(*) FILTER (WHERE has_uri) AS n_uri, count(*) FILTER (WHERE NOT has_uri) AS n_text_only
    FROM dct GROUP BY sector
),
signals AS (
    SELECT * FROM (VALUES (1, 'hierarchyType'), (2, 'media type'), (3, 'dc:type')) AS t(signal_order, signal)
)
SELECT z.sector, l.sector_label, g.signal, z.n_records, coalesce(c.n, 0) AS n_with_signal,
       round(100.0 * coalesce(c.n, 0) / z.n_records, 2) AS pct_with_signal,
       t.value AS top_value,
       CASE g.signal WHEN 'hierarchyType' THEN h.htype_label
                     WHEN 'media type' THEN m.mediatype_label
                     ELSE t.value END AS top_label,
       t.n AS n_top, round(100.0 * t.n / z.n_records, 2) AS pct_top,
       CASE WHEN g.signal = 'dc:type' THEN d.n_uri END AS n_uri,
       CASE WHEN g.signal = 'dc:type' THEN round(100.0 * d.n_uri / z.n_records, 2) END AS pct_uri,
       CASE WHEN g.signal = 'dc:type' THEN d.n_text_only END AS n_text_only,
       CASE WHEN g.signal = 'dc:type' THEN round(100.0 * d.n_text_only / z.n_records, 2) END AS pct_text_only
FROM size z
CROSS JOIN signals g
LEFT JOIN carriers c ON c.signal = g.signal AND c.sector = z.sector
LEFT JOIN top t ON t.signal = g.signal AND t.sector = z.sector
LEFT JOIN dct_split d ON d.sector = z.sector
LEFT JOIN htype_labels h ON h.hierarchy_type = t.value
LEFT JOIN mediatype_labels m ON 'mt' || lpad(m.mediatype::VARCHAR, 3, '0') = t.value
LEFT JOIN sector_labels l ON l.sector = z.sector
ORDER BY z.sector, g.signal_order
