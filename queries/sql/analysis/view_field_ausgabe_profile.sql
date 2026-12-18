-- view_field_ausgabe_profile: forms of the portal view field "Ausgabe" (field_key flex_bibl_005; record_fields,
-- choice between
-- rdam:P30133 "has designation of edition" and rdam:P30107 "has edition statement";
-- Run with --root data/analysis. "Elektronische Ausgabe" (flex_bibl_007, 10,385 values) is a separate field, not here.
-- Classes (first match wins; case-insensitive; value trimmed):
--   numeric_only          digits only ("2")
--   with_responsibility   contains " / " or hrsg. / bearb. / übers. (also Hrsg, Bearb, Übers without dot)
--   designation_only      a digit + an edition word (aufl, ausg, ed., edition, éd, impr, nachdr, neudr, print, abdr)
--   designation_no_number an edition word without a digit ("Neue Ausg.", "Erstausg.") [added: not in the request]
--   music_or_copy_form    no edition word, but a notated-music presentation form or copy state: partitur, stimme,
--                         klavier, libretto, textbuch, chor, abschrift, autograph, bindeeinheit [added after the first
--                         run: they were the most frequent 'other' values]
--   other                 anything else
-- values = distinct values per record (a repeated identical value in one record counts once); records = distinct
-- obj_id; pct_of_sector_values = share of the sector's values; examples = 3 distinct values (lowest hash).
-- Per sector (repeated on each row): sector_records_with_field, sector_records_total (objects), sector_distinct_values.
WITH v AS (
    SELECT DISTINCT r.obj_id, o.sector::VARCHAR AS sector, trim(r.value) AS val
    FROM record_fields r JOIN objects o USING (obj_id)
    WHERE r.block = 'view' AND r.field_key = 'flex_bibl_005' AND r.json_path LIKE '%.content'
      AND nullif(trim(r.value), '') IS NOT NULL
),
c AS (
    SELECT *,
           CASE WHEN regexp_matches(val, '^\d+$') THEN 'numeric_only'
                WHEN contains(val, ' / ') OR regexp_matches(val, '(hrsg|bearb|übers)', 'i') THEN 'with_responsibility'
                WHEN regexp_matches(val, '\d')
                     AND regexp_matches(val, '(aufl|ausg|\bed\.|edition|éd|impr|nachdr|neudr|print|abdr|editio)', 'i')
                     THEN 'designation_only'
                WHEN regexp_matches(val, '(aufl|ausg|\bed\.|edition|éd|impr|nachdr|neudr|print|abdr|editio)', 'i')
                     THEN 'designation_no_number'
                WHEN regexp_matches(val, '(partitur|stimme|klavier|libretto|textbuch|chor|abschrift|autograph|bindeeinheit)', 'i')
                     THEN 'music_or_copy_form'
                ELSE 'other' END AS pattern_class
    FROM v
),
agg AS (
    SELECT sector, pattern_class, count(*) AS n_values, count(DISTINCT obj_id) AS n_records,
           list(DISTINCT val ORDER BY hash(val))[1:3] AS ex
    FROM c GROUP BY GROUPING SETS ((sector, pattern_class), (pattern_class))
),
sec AS (
    SELECT sector, count(DISTINCT obj_id) AS recs_with_field, count(DISTINCT val) AS distinct_values
    FROM c GROUP BY GROUPING SETS ((sector), ())
),
tot AS (
    SELECT sector::VARCHAR AS sector, count(*) AS recs_total FROM objects GROUP BY GROUPING SETS ((sector), ())
)
SELECT a.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = a.sector), 'All') AS sector_label,
       a.pattern_class, a.n_values, a.n_records,
       round(100.0 * a.n_values / sum(a.n_values) OVER (PARTITION BY a.sector), 2) AS pct_of_sector_values,
       s.recs_with_field AS sector_records_with_field, t.recs_total AS sector_records_total,
       s.distinct_values AS sector_distinct_values,
       array_to_string(a.ex, ' | ') AS examples
FROM agg a
JOIN sec s ON s.sector IS NOT DISTINCT FROM a.sector
JOIN tot t ON t.sector IS NOT DISTINCT FROM a.sector
ORDER BY a.sector::BIGINT NULLS FIRST, a.n_values DESC;
