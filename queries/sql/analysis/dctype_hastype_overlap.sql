-- dctype_hastype_overlap: how often ProvidedCHO dc:type (dcType) and edm:hasType (hasType) coincide per record, per
-- E1 SPARQL tested object type through dc:type only, and for GND
-- 4076645-7 "Reisebericht" hasType covers 2,079 records, dc:type 1,297: e1_reisebericht_type_properties.sql).
-- Long format, one row per sector (0 = all) x section x category:
--   presence      both / dcType_only / hasType_only / neither; share of the sector's records
--   both_overlap  records with both: shared_iri (at least one identical target on both: external IRI, http and https
--                 d-nb.info counted as one, or the same internal Concept node), no_shared_both_iri (each property has
--                 at least one IRI or node target, none shared), literal_involved (one or both properties have
--                 literals only); share of the records with both. For literal_involved, n_literal_equals_label counts
--                 records where a dcType literal equals a hasType label (trimmed, lower-cased).
--   value_kind    statements per property x value_kind (node_ext, node_int, ext_uri, literal, …), share of that property's
--                 statements in the sector.
-- AAT vs GND for one idea counts as different targets. Run with --root data/analysis (or data/analysis_goethe_faust).
WITH
t AS (
    SELECT sector::INTEGER AS sector, obj_id, property, value_kind, label,
           CASE WHEN value_kind = 'literal' OR target_uri IS NULL THEN NULL
                ELSE regexp_replace(target_uri, '^https://d-nb\.info/', 'http://d-nb.info/') END AS tgt
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('dcType', 'hasType')
),
per_rec AS (
    SELECT sector, obj_id,
           bool_or(property = 'dcType') AS has_dc, bool_or(property = 'hasType') AS has_ht,
           bool_or(property = 'dcType' AND tgt IS NOT NULL) AS dc_iri,
           bool_or(property = 'hasType' AND tgt IS NOT NULL) AS ht_iri
    FROM t GROUP BY sector, obj_id
),
shared AS (
    SELECT DISTINCT a.obj_id FROM t a JOIN t b ON b.obj_id = a.obj_id AND b.tgt = a.tgt
    WHERE a.property = 'dcType' AND b.property = 'hasType'
),
lit_eq AS (
    SELECT DISTINCT a.obj_id FROM t a JOIN t b ON b.obj_id = a.obj_id
    WHERE a.property = 'dcType' AND a.value_kind = 'literal' AND b.property = 'hasType'
      AND lower(trim(a.label)) = lower(trim(b.label)) AND trim(a.label) <> ''
),
sizes AS (SELECT sector::INTEGER AS sector, count(*) AS n FROM objects GROUP BY 1),
presence AS (
    SELECT z.sector, c.category,
           CASE c.category
               WHEN 'both' THEN count(*) FILTER (WHERE r.has_dc AND r.has_ht)
               WHEN 'dcType_only' THEN count(*) FILTER (WHERE r.has_dc AND NOT r.has_ht)
               WHEN 'hasType_only' THEN count(*) FILTER (WHERE r.has_ht AND NOT r.has_dc)
           END AS n_records,
           z.n AS denominator
    FROM sizes z
    CROSS JOIN (VALUES ('both'), ('dcType_only'), ('hasType_only')) c(category)
    LEFT JOIN per_rec r USING (sector)
    GROUP BY z.sector, c.category, z.n
),
presence_all AS (
    SELECT * FROM presence
    UNION ALL
    SELECT p.sector, 'neither', z.n - sum(p.n_records), z.n
    FROM presence p JOIN sizes z USING (sector) GROUP BY p.sector, z.n
),
overlap AS (
    SELECT r.sector,
           CASE WHEN s.obj_id IS NOT NULL THEN 'shared_iri'
                WHEN r.dc_iri AND r.ht_iri THEN 'no_shared_both_iri'
                ELSE 'literal_involved' END AS category,
           count(*) AS n_records,
           count(*) FILTER (WHERE le.obj_id IS NOT NULL) AS n_literal_equals_label
    FROM per_rec r
    LEFT JOIN shared s USING (obj_id)
    LEFT JOIN lit_eq le USING (obj_id)
    WHERE r.has_dc AND r.has_ht
    GROUP BY ALL
),
overlap_all AS (
    SELECT o.sector, o.category, o.n_records, o.n_literal_equals_label,
           sum(o.n_records) OVER (PARTITION BY o.sector) AS denominator
    FROM overlap o
),
vk AS (
    SELECT sector, property || ':' || value_kind AS category,
           count(*) AS n, property
    FROM t GROUP BY ALL
),
vk_all AS (
    SELECT sector, category, n AS n_records, sum(n) OVER (PARTITION BY sector, property) AS denominator FROM vk
),
unioned AS (
    SELECT 'presence' AS section, sector, category, n_records, NULL::BIGINT AS n_literal_equals_label, denominator
    FROM presence_all
    UNION ALL
    SELECT 'both_overlap', sector, category, n_records, n_literal_equals_label, denominator FROM overlap_all
    UNION ALL
    SELECT 'value_kind', sector, category, n_records, NULL, denominator FROM vk_all
),
with_total AS (
    SELECT * FROM unioned
    UNION ALL
    SELECT section, 0, category, sum(n_records), sum(n_literal_equals_label), NULL FROM unioned
    GROUP BY section, category
),
totals_fixed AS (
    SELECT w.section, w.sector, w.category, w.n_records, w.n_literal_equals_label,
           coalesce(w.denominator,
                    CASE w.section
                        WHEN 'presence' THEN (SELECT sum(n) FROM sizes)
                        ELSE sum(w.n_records) OVER (PARTITION BY w.section, w.sector,
                                                    CASE WHEN w.section = 'value_kind'
                                                         THEN split_part(w.category, ':', 1) END)
                    END) AS denominator
    FROM with_total w
)
SELECT f.sector, coalesce(l.sector_label, 'All sectors') AS sector_label, f.section, f.category,
       f.n_records AS n, f.denominator, round(100.0 * f.n_records / f.denominator, 2) AS pct,
       f.n_literal_equals_label
FROM totals_fixed f LEFT JOIN sector_labels l ON l.sector = f.sector
ORDER BY f.sector, list_position(['presence', 'both_overlap', 'value_kind'], f.section), f.category
