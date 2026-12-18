-- sammlung_equals_provider: records whose portal "Sammlung" value (flex_mus_neu_450) equals, case-insensitive and
-- trimmed, the record's data provider or provider name, per sector, with the top equal values, for the 2026-12-15
-- freeze. Run with --root data/analysis.
-- Names compared: Aggregation dataProvider label (edm:dataProvider), Aggregation provider label (edm:provider), and
-- the provider-name of the record's provider_id (providers view, provider-info block).
-- section 'count': per sector (NULL = all) the records with Sammlung and with an equal value per name source and any.
-- section 'top': the 10 most frequent equal values per sector, with records.
-- sector is grouped as text (DuckDB perfect-hash aggregate error on GROUPING SETS, 2026-12-12).
WITH v AS (
    SELECT DISTINCT sector::VARCHAR AS sector, obj_id, trim(value) AS val, lower(trim(value)) AS k
    FROM record_fields
    WHERE block = 'view' AND field_key = 'flex_mus_neu_450' AND nullif(trim(value), '') IS NOT NULL
),
names AS (
    SELECT s.obj_id, CASE s.property WHEN 'dataProvider' THEN 'dataProvider' ELSE 'provider' END AS src, lower(trim(s.label)) AS k
    FROM statements s SEMI JOIN v ON v.obj_id = s.obj_id
    WHERE s.class = 'Aggregation' AND s.property IN ('dataProvider', 'provider') AND s.label IS NOT NULL
    UNION ALL
    SELECT o.obj_id, 'provider_name', lower(trim(p.value))
    FROM objects o SEMI JOIN v ON v.obj_id = o.obj_id
    JOIN providers p ON p.provider_id = o.provider_id AND p.json_path = 'provider-info.provider-name'
),
hit AS (
    SELECT v.sector, v.obj_id, v.val, n.src FROM v JOIN names n ON n.obj_id = v.obj_id AND n.k = v.k
),
rec AS (
    SELECT v.sector, v.obj_id,
           bool_or(h.src = 'dataProvider') AS eq_dp, bool_or(h.src = 'provider') AS eq_p,
           bool_or(h.src = 'provider_name') AS eq_pn, bool_or(h.obj_id IS NOT NULL) AS eq_any
    FROM v LEFT JOIN hit h ON h.obj_id = v.obj_id AND h.val = v.val
    GROUP BY v.sector, v.obj_id
),
cnt AS (
    SELECT sector, count(*) AS n_records,
           count(*) FILTER (WHERE eq_dp) AS n_eq_dataprovider,
           count(*) FILTER (WHERE eq_p) AS n_eq_provider,
           count(*) FILTER (WHERE eq_pn) AS n_eq_provider_name,
           count(*) FILTER (WHERE eq_any) AS n_eq_any
    FROM rec GROUP BY GROUPING SETS ((sector), ())
),
top AS (
    SELECT sector, val, n FROM (
        SELECT sector, val, count(DISTINCT obj_id) AS n,
               row_number() OVER (PARTITION BY sector ORDER BY count(DISTINCT obj_id) DESC, val) AS rk
        FROM hit GROUP BY sector, val)
    WHERE rk <= 10
)
SELECT 'count' AS section, c.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = c.sector), 'All') AS sector_label,
       NULL AS value, n_records, n_eq_dataprovider, n_eq_provider, n_eq_provider_name, n_eq_any,
       round(100.0 * n_eq_any / n_records, 2) AS pct_eq_any
FROM cnt c
UNION ALL
SELECT 'top', t.sector::BIGINT, (SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = t.sector),
       val, n, NULL, NULL, NULL, NULL, NULL
FROM top t
ORDER BY section, sector NULLS FIRST, n_records DESC;
