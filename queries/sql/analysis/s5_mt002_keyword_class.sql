-- Sector 5 image records (mediatype 2) by the keyword class of their dc:type (rule as in
-- s5_mt002_dctype_profile.sql). A record counts once per class it has; "photograph only"
-- counts records whose every dc:type is a photograph keyword.
WITH r AS (SELECT obj_id FROM objects WHERE sector = 5 AND mediatype = 2),
t AS (
    SELECT DISTINCT obj_id, trim(label) AS dctype
    FROM statements
    WHERE sector = 5 AND class = 'ProvidedCHO' AND property = 'dcType'
),
c AS (
    SELECT r.obj_id,
        CASE
            WHEN t.dctype IS NULL THEN 'no dc:type'
            WHEN regexp_matches(lower(t.dctype), 'foto|photo|dia$|dia |diapositiv|negativ|kontaktbogen|abzug|lichtbild|glasplatte|aufnahme') THEN 'photograph'
            WHEN regexp_matches(lower(t.dctype), 'postkarte|ansichtskarte') THEN 'postcard'
            WHEN regexp_matches(lower(t.dctype), 'zeichnung|druck|grafik|graphik|gemälde|malerei|aquarell|radierung|stich|lithogra|holzschnitt|plakat|karte|plan') THEN 'non-photographic image'
            ELSE 'other (subject type or unclear)'
        END AS keyword_class
    FROM r LEFT JOIN t USING (obj_id)
),
per_rec AS (
    SELECT obj_id, list_distinct(list(keyword_class)) AS classes FROM c GROUP BY obj_id
),
total AS (SELECT count(*) AS n FROM r)
SELECT 'any: ' || k AS bucket, count(*) AS records, round(100.0 * count(*) / any_value(total.n), 2) AS pct
FROM per_rec, unnest(classes) AS u(k), total GROUP BY k
UNION ALL
SELECT 'photograph only', count(*), round(100.0 * count(*) / any_value(total.n), 2)
FROM per_rec, total WHERE classes = ['photograph']
UNION ALL
SELECT 'all s5 mt002 records', any_value(total.n), 100.0 FROM total
ORDER BY records DESC;
