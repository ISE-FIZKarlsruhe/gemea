-- Sector 5 (Media Library) image records (mediatype 2): are they all documentation photographs?
-- One row per dc:type value with record count, share of all s5 mt002 records, number of datasets,
-- the largest dataset, and a rough keyword class: photograph, non-photographic image, postcard
-- (photographic or printed), or other (mostly the type of the subject shown, e.g. Wohnhaus).
-- Records without dc:type appear as dctype NULL. A record with two dc:types counts under both.
WITH r AS (
    SELECT obj_id, dataset_label FROM objects WHERE sector = 5 AND mediatype = 2
),
total AS (SELECT count(*) AS n FROM r),
t AS (
    SELECT DISTINCT obj_id, trim(label) AS dctype
    FROM statements
    WHERE sector = 5 AND class = 'ProvidedCHO' AND property = 'dcType'
),
j AS (
    SELECT r.obj_id, r.dataset_label, t.dctype FROM r LEFT JOIN t USING (obj_id)
),
per_ds AS (
    SELECT dctype, dataset_label, count(*) AS n,
           row_number() OVER (PARTITION BY dctype ORDER BY count(*) DESC) AS rk
    FROM j GROUP BY dctype, dataset_label
),
agg AS (
    SELECT dctype, count(DISTINCT obj_id) AS records, count(DISTINCT dataset_label) AS datasets
    FROM j GROUP BY dctype
)
SELECT
    a.dctype,
    CASE
        WHEN a.dctype IS NULL THEN 'no dc:type'
        WHEN regexp_matches(lower(a.dctype), 'foto|photo|dia$|dia |diapositiv|negativ|kontaktbogen|abzug|lichtbild|glasplatte|aufnahme')
            THEN 'photograph'
        WHEN regexp_matches(lower(a.dctype), 'postkarte|ansichtskarte')
            THEN 'postcard'
        WHEN regexp_matches(lower(a.dctype), 'zeichnung|druck|grafik|graphik|gemälde|malerei|aquarell|radierung|stich|lithogra|holzschnitt|plakat|karte|plan')
            THEN 'non-photographic image'
        ELSE 'other (subject type or unclear)'
    END AS keyword_class,
    a.records,
    round(100.0 * a.records / total.n, 2) AS pct_of_s5_mt002,
    a.datasets,
    p.dataset_label AS top_dataset,
    p.n AS top_dataset_records
FROM agg a
CROSS JOIN total
LEFT JOIN per_ds p ON p.dctype IS NOT DISTINCT FROM a.dctype AND p.rk = 1
ORDER BY a.records DESC;
