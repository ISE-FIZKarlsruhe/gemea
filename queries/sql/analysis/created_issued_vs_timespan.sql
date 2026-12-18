-- created_issued_vs_timespan: how a record's ProvidedCHO date literals relate to the edm:TimeSpan of its production,
-- creation or publication event, per sector, date property and class, for `cls-D64 time spans as blank nodes per
-- record`. Run with --root data/analysis.
-- D (date literals): statements class 'ProvidedCHO', property 'created' (dcterms:created), 'issued' (dcterms:issued),
--   'date' (dc:date); label = the delivered text. A record with several values of one property uses all of them.
--   Years (D and T alike): every 4-digit number up to 2100 standing alone (\b\d{4}\b): "1800" -> 1800-1800,
--   "1800-1825" / "1800/1825" -> 1800-1825, "28.07.1961" / "1963-08-17" -> 1961 / 1963,
--   "1932-01-01/1932-12-31" -> 1932-1932; D range = smallest to largest year found (so "1900, Nachdruck 1975" ->
--   1900-1975); also an 8-digit compact date ("17991215" -> 1799) and a bare 1-3 digit year ("959").
--   D texts with v. Chr. / BC are d_unparsed.
-- T (time span): Event nodes of the record whose hasType is lido00007 Production, lido00012 Creation or lido00228
--   Publishing, alias URIs eventType/production, eventType/creation, eventType/publication included (https read as
--   http); their occuredAt TimeSpan node's begin / end, read with the year rule above (the bounds are raw strings:
--   "1995", "1881-01-01", "[ca. 1991]", "24.03.1923", "17991215"; century_timespan_offset.sql reads only a leading
--   number, which misreads "24.03.1923" as 24). Several such
--   events or spans: the smallest begin and the largest end year, as century_timespan_offset.sql does. A missing
--   bound takes the other.
-- class per record x property (universe: records with D or T):
--   no_timespan  D, no T          no_date   T, no D
--   equal        D years = T years
--   inside       D within T (not equal)      contains  T within D (not equal)
--   overlap      partly overlapping          disjoint  no common year
--   d_century    D has no 4-digit year but names a century ("Anfang des 18. Jahrhunderts"; see
--                century_timespan_offset.sql)
--   d_unparsed   D has no readable year (or is BC)
--   t_unparsed   D readable, the record has such a span but no readable year in it
--   no_date_t_unparsed  no D, span without a readable year
-- section 'class': records, pct of the sector x property universe, pct_of_comparable = share among the records where
--   D and T are both readable (equal / inside / contains / overlap / disjoint), one example (obj_id, D text, T years).
-- section 'top_provider': the 10 providers with most records per property x class, for disjoint and contains.
WITH d_raw AS (
    SELECT sector, obj_id, property, trim(label) AS txt
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('created', 'issued', 'date') AND nullif(trim(label), '') IS NOT NULL
),
d_yr AS (
    SELECT sector, obj_id, property, txt,
           regexp_matches(txt, 'v\.\s*Chr|vor Chr|BC') AS is_bc,
           regexp_matches(txt, '\d{1,2}\.\s*(Jahrhundert|Jh)') AS is_century,
           list_concat(list_filter(list_transform(regexp_extract_all(txt, '\b(\d{4})\b', 1), x -> TRY_CAST(x AS INTEGER)), y -> y <= 2100), CASE WHEN regexp_matches(trim(txt), '^\d{8}$') THEN [TRY_CAST(left(trim(txt), 4) AS INTEGER)] WHEN regexp_matches(trim(txt), '^-?\d{1,3}$') THEN [TRY_CAST(trim(txt) AS INTEGER)] ELSE [] END) AS yrs
    FROM d_raw
),
d AS (
    SELECT sector, obj_id, property, min(txt) AS d_text,
           min(list_min(yrs)) FILTER (WHERE NOT is_bc) AS d0, max(list_max(yrs)) FILTER (WHERE NOT is_bc) AS d1,
           bool_or(is_century) AS any_century
    FROM d_yr GROUP BY sector, obj_id, property
),
ev AS (
    SELECT DISTINCT obj_id, node_uri
    FROM statements
    WHERE class = 'Event' AND property = 'hasType'
      AND replace(target_uri, 'https://', 'http://') IN (
          'http://terminology.lido-schema.org/lido00007', 'http://terminology.lido-schema.org/lido00012',
          'http://terminology.lido-schema.org/lido00228', 'http://terminology.lido-schema.org/eventType/production',
          'http://terminology.lido-schema.org/eventType/creation',
          'http://terminology.lido-schema.org/eventType/publication')
),
span_ref AS (
    SELECT DISTINCT s.obj_id, s.target_uri AS ts_uri
    FROM statements s SEMI JOIN ev USING (obj_id, node_uri)
    WHERE s.class = 'Event' AND s.property = 'occuredAt' AND s.target_uri IS NOT NULL
),
t AS (
    SELECT ts.sector, ts.obj_id,
           min(list_min(list_concat(list_filter(list_transform(regexp_extract_all(ts.label, '\b(\d{4})\b', 1), x -> TRY_CAST(x AS INTEGER)), y -> y <= 2100), CASE WHEN regexp_matches(trim(ts.label), '^\d{8}$') THEN [TRY_CAST(left(trim(ts.label), 4) AS INTEGER)] WHEN regexp_matches(trim(ts.label), '^-?\d{1,3}$') THEN [TRY_CAST(trim(ts.label) AS INTEGER)] ELSE [] END))) FILTER (WHERE ts.property = 'begin') AS b,
           max(list_max(list_concat(list_filter(list_transform(regexp_extract_all(ts.label, '\b(\d{4})\b', 1), x -> TRY_CAST(x AS INTEGER)), y -> y <= 2100), CASE WHEN regexp_matches(trim(ts.label), '^\d{8}$') THEN [TRY_CAST(left(trim(ts.label), 4) AS INTEGER)] WHEN regexp_matches(trim(ts.label), '^-?\d{1,3}$') THEN [TRY_CAST(trim(ts.label) AS INTEGER)] ELSE [] END))) FILTER (WHERE ts.property = 'end') AS e,
           true AS has_span
    FROM statements ts SEMI JOIN span_ref r ON r.obj_id = ts.obj_id AND r.ts_uri = ts.node_uri
    WHERE ts.class = 'TimeSpan' AND ts.property IN ('begin', 'end')
    GROUP BY ts.sector, ts.obj_id
),
t2 AS (
    SELECT sector, obj_id, coalesce(b, e) AS t0, coalesce(e, b) AS t1 FROM t
),
props(property) AS (VALUES ('created'), ('issued'), ('date')),
u AS (
    SELECT coalesce(d.sector, t2.sector) AS sector, coalesce(d.obj_id, t2.obj_id) AS obj_id,
           coalesce(d.property, t2.property) AS property, d.d_text, d.d0, d.d1, d.any_century,
           d.obj_id IS NOT NULL AS has_d, t2.obj_id IS NOT NULL AS has_t, t2.t0, t2.t1
    FROM d FULL JOIN (SELECT t2.*, p.property FROM t2, props p) t2
         ON t2.obj_id = d.obj_id AND t2.property = d.property
),
c AS (
    SELECT *,
           CASE WHEN NOT has_d AND t0 IS NULL THEN 'no_date_t_unparsed'
                WHEN NOT has_d THEN 'no_date'
                WHEN d0 IS NULL AND any_century THEN 'd_century'
                WHEN d0 IS NULL THEN 'd_unparsed'
                WHEN t0 IS NULL AND has_t THEN 't_unparsed'
                WHEN t0 IS NULL THEN 'no_timespan'
                WHEN d0 = t0 AND d1 = t1 THEN 'equal'
                WHEN d0 >= t0 AND d1 <= t1 THEN 'inside'
                WHEN d0 <= t0 AND d1 >= t1 THEN 'contains'
                WHEN d0 <= t1 AND d1 >= t0 THEN 'overlap'
                ELSE 'disjoint' END AS cls
    FROM u
),
cell AS (
    SELECT sector::VARCHAR AS sector, property, cls, count(*) AS n,
           arg_min(obj_id, hash(obj_id)) AS ex_obj_id,
           arg_min(d_text, hash(obj_id)) AS ex_d_text,
           arg_min(CASE WHEN t0 IS NULL THEN NULL ELSE t0::VARCHAR || '-' || t1::VARCHAR END, hash(obj_id)) AS ex_t_years
    FROM c GROUP BY GROUPING SETS ((sector, property, cls), (property, cls))
),
prov AS (
    SELECT c.property, c.cls, o.provider_id, any_value(c.sector) AS sector, count(*) AS n,
           row_number() OVER (PARTITION BY c.property, c.cls ORDER BY count(*) DESC) AS rk
    FROM c JOIN (SELECT obj_id, provider_id FROM objects) o USING (obj_id)
    WHERE c.cls IN ('disjoint', 'contains')
    GROUP BY c.property, c.cls, o.provider_id
),
pname AS (
    SELECT provider_id, min(value) AS provider_name FROM providers
    WHERE json_path = 'provider-info.provider-name' GROUP BY provider_id
)
SELECT 'class' AS section, x.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = x.sector), 'All') AS sector_label,
       x.property, x.cls AS class, x.n AS n_records,
       round(100.0 * x.n / sum(x.n) OVER (PARTITION BY x.sector, x.property), 2) AS pct,
       CASE WHEN x.cls IN ('equal', 'inside', 'contains', 'overlap', 'disjoint') THEN round(100.0 * x.n / sum(x.n) FILTER (
           WHERE x.cls IN ('equal', 'inside', 'contains', 'overlap', 'disjoint')) OVER (PARTITION BY x.sector, x.property), 2)
       END AS pct_of_comparable,
       NULL AS provider_id, NULL AS provider_name, x.ex_obj_id, x.ex_d_text, x.ex_t_years
FROM cell x
UNION ALL
SELECT 'top_provider', p.sector, (SELECT sector_label FROM sector_labels l WHERE l.sector = p.sector),
       p.property, p.cls, p.n, NULL, NULL, p.provider_id, n.provider_name, NULL, NULL, NULL
FROM prov p LEFT JOIN pname n USING (provider_id) WHERE p.rk <= 10
ORDER BY section, property, sector NULLS FIRST, n_records DESC;
