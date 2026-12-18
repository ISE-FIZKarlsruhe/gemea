-- What a sector 3 record with dc:type "Diapositiv" describes: the share of these records that
-- carry each ProvidedCHO property, with an example value. Photo-side properties (creator =
-- photographer, created/date = date taken) vs monument-side ones (place, construction date)
-- decide whether the record is the photograph (mocho:ImageWork) or the monument.
WITH d AS (
    SELECT DISTINCT obj_id FROM statements
    WHERE sector = 3 AND class = 'ProvidedCHO' AND property = 'dcType' AND trim(label) = 'Diapositiv'
),
n AS (SELECT count(*) AS total FROM d)
SELECT
    s.class,
    s.property,
    count(DISTINCT s.obj_id) AS records,
    round(100.0 * count(DISTINCT s.obj_id) / any_value(n.total), 1) AS pct_of_diapositiv,
    min(coalesce(s.label, s.target_uri)) AS example_value
FROM statements s JOIN d USING (obj_id), n
WHERE s.sector = 3 AND s.class IN ('ProvidedCHO', 'Agent', 'Event', 'Place', 'TimeSpan')
GROUP BY s.class, s.property
ORDER BY records DESC;
