-- faust_first_editions: sector 2 records of the first printings of Goethe's Faust, Part One (1808) and Part Two
-- (1832, in "Goethe's nachgelassene Werke, 1"), one row per record (= one held copy), with provider and dataset. For the
-- skos:example values of the mocho WEMI hubs.
WITH t AS (
  SELECT obj_id, label AS title FROM statements
  WHERE sector = 2 AND class = 'ProvidedCHO' AND property = 'title'
    AND (regexp_matches(label, '^Faust ?: ?[Ee]ine Trag')
         OR (label ILIKE '%nachgelassene Werke, 1%' AND label ILIKE '%faust%'))
), d AS (
  SELECT obj_id, label AS issued FROM statements
  WHERE sector = 2 AND class = 'ProvidedCHO' AND property = 'issued' AND (label LIKE '%1808%' OR label LIKE '%1832%')
)
SELECT t.obj_id, t.title, d.issued, o.provider_id, o.dataset_label
FROM t JOIN d USING (obj_id)
JOIN objects o ON o.obj_id = t.obj_id AND o.sector = 2
ORDER BY d.issued, t.title, t.obj_id;
