-- sammlung_bestand_overlap: providers that use the portal view fields "Sammlung" (flex_mus_neu_450) and "Bestand"
-- (flex_arch_001), and the (provider, value) pairs that occur in both fields, per sector, for cls-D58 node keys
-- (collection vs fonds IRIs keyed by provider + value). Run with --root data/analysis.
-- provider = objects.provider_id (cortex provider-id); provider name from the providers view.
-- mode 'exact' = value as given; 'norm' = trim, lower-case, whitespace runs collapsed to one space.
-- section 'providers': per sector (NULL = all) providers using Sammlung, Bestand, both.
-- section 'overlap': per mode and sector, pairs in both fields, records behind them (Sammlung, Bestand, distinct).
-- section 'both_provider': each provider using both fields, with records per field.
-- section 'example': up to 20 overlap pairs (mode norm), most records first.
-- section 'semicolon': per field and sector, distinct values and records with ';' in the value (pct = share of values).
-- An empty 'example' section and n_pairs 0 in 'overlap' mean no pair occurs in both fields.
WITH v AS (
    SELECT DISTINCT r.sector::VARCHAR AS sector, o.provider_id, r.obj_id,
           CASE r.field_key WHEN 'flex_mus_neu_450' THEN 'Sammlung' ELSE 'Bestand' END AS field,
           r.value AS v_exact,
           lower(regexp_replace(trim(r.value), '\s+', ' ', 'g')) AS v_norm
    FROM record_fields r JOIN (SELECT obj_id, provider_id FROM objects) o USING (obj_id)
    WHERE r.block = 'view' AND r.field_key IN ('flex_mus_neu_450', 'flex_arch_001')
      AND nullif(trim(r.value), '') IS NOT NULL
),
pv AS (
    SELECT sector, provider_id, bool_or(field = 'Sammlung') AS s, bool_or(field = 'Bestand') AS b
    FROM v GROUP BY sector, provider_id
),
prov AS (
    SELECT sector, count(*) FILTER (WHERE s) AS n_s, count(*) FILTER (WHERE b) AS n_b, count(*) FILTER (WHERE s AND b) AS n_both
    FROM pv GROUP BY sector
    UNION ALL
    SELECT NULL, count(*) FILTER (WHERE s), count(*) FILTER (WHERE b), count(*) FILTER (WHERE s AND b)
    FROM (SELECT provider_id, bool_or(s) AS s, bool_or(b) AS b FROM pv GROUP BY provider_id)
),
both_v AS (
    SELECT v.* FROM v SEMI JOIN pv ON pv.sector = v.sector AND pv.provider_id = v.provider_id AND pv.s AND pv.b
),
long AS (
    SELECT 'exact' AS mode, sector, provider_id, obj_id, field, v_exact AS val FROM both_v
    UNION ALL
    SELECT 'norm', sector, provider_id, obj_id, field, v_norm FROM both_v
),
pairs AS (
    SELECT mode, sector, provider_id, val,
           count(DISTINCT obj_id) FILTER (WHERE field = 'Sammlung') AS n_rec_s,
           count(DISTINCT obj_id) FILTER (WHERE field = 'Bestand') AS n_rec_b,
           count(DISTINCT obj_id) AS n_rec
    FROM long GROUP BY mode, sector, provider_id, val
    HAVING n_rec_s > 0 AND n_rec_b > 0
),
ov AS (
    SELECT mode, sector, count(*) AS n_pairs, sum(n_rec_s) AS n_rec_s, sum(n_rec_b) AS n_rec_b, sum(n_rec) AS n_rec
    FROM pairs GROUP BY mode, sector
    UNION ALL
    SELECT m.mode, NULL, count(p.val), coalesce(sum(p.n_rec_s), 0), coalesce(sum(p.n_rec_b), 0), coalesce(sum(p.n_rec), 0)
    FROM (VALUES ('exact'), ('norm')) m(mode) LEFT JOIN pairs p ON p.mode = m.mode GROUP BY m.mode
),
bp AS (
    SELECT sector, provider_id,
           count(DISTINCT obj_id) FILTER (WHERE field = 'Sammlung') AS n_rec_s,
           count(DISTINCT obj_id) FILTER (WHERE field = 'Bestand') AS n_rec_b,
           count(DISTINCT obj_id) AS n_rec
    FROM both_v GROUP BY sector, provider_id
),
ex AS (
    SELECT * FROM pairs WHERE mode = 'norm' ORDER BY n_rec DESC, provider_id, val LIMIT 20
),
semic AS (
    SELECT field, sector, count(DISTINCT v_exact) AS n_values,
           count(DISTINCT v_exact) FILTER (WHERE contains(v_exact, ';')) AS n_values_semi,
           count(DISTINCT obj_id) AS n_records,
           count(DISTINCT obj_id) FILTER (WHERE contains(v_exact, ';')) AS n_records_semi
    FROM v GROUP BY field, sector
    UNION ALL
    SELECT field, NULL, count(DISTINCT v_exact), count(DISTINCT v_exact) FILTER (WHERE contains(v_exact, ';')),
           count(DISTINCT obj_id), count(DISTINCT obj_id) FILTER (WHERE contains(v_exact, ';'))
    FROM v GROUP BY field
),
pname AS (
    SELECT provider_id, min(value) AS provider_name FROM providers
    WHERE json_path = 'provider-info.provider-name' GROUP BY provider_id
)
SELECT 'providers' AS section, NULL AS mode, NULL AS field, p.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = p.sector), 'All') AS sector_label,
       NULL AS provider_id, NULL AS provider_name, NULL AS value,
       n_s AS n_providers_sammlung, n_b AS n_providers_bestand, n_both AS n_providers_both,
       NULL::BIGINT AS n_pairs_or_values, NULL::BIGINT AS n_semi_values, NULL::BIGINT AS n_semi_records,
       NULL::BIGINT AS n_records_sammlung, NULL::BIGINT AS n_records_bestand, NULL::BIGINT AS n_records,
       NULL::DOUBLE AS pct
FROM prov p
UNION ALL
SELECT 'overlap', mode, NULL, o.sector::BIGINT,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = o.sector), 'All'),
       NULL, NULL, NULL, NULL, NULL, NULL, n_pairs, NULL, NULL, n_rec_s, n_rec_b, n_rec, NULL
FROM ov o
UNION ALL
SELECT 'example', mode, NULL, e.sector::BIGINT,
       (SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = e.sector),
       e.provider_id, n.provider_name, e.val, NULL, NULL, NULL, NULL, NULL, NULL, n_rec_s, n_rec_b, n_rec, NULL
FROM ex e LEFT JOIN pname n USING (provider_id)
UNION ALL
SELECT 'both_provider', NULL, NULL, b.sector::BIGINT,
       (SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = b.sector),
       b.provider_id, n.provider_name, NULL, NULL, NULL, NULL, NULL, NULL, NULL, n_rec_s, n_rec_b, n_rec, NULL
FROM bp b LEFT JOIN pname n USING (provider_id)
UNION ALL
SELECT 'semicolon', NULL, field, s.sector::BIGINT,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = s.sector), 'All'),
       NULL, NULL, NULL, NULL, NULL, NULL, n_values, n_values_semi, n_records_semi, NULL, NULL, n_records,
       round(100.0 * n_values_semi / n_values, 2)
FROM semic s
ORDER BY section, mode, field, sector NULLS FIRST, n_records DESC;
