-- item_level_signals: candidate signals that a DDB record describes one exemplar (mocho cls-D41: the WEMI level
-- follows what the record describes; copy-specific description or a unique object -> mocho:Item). Per sector and
-- signal: distinct records and one example obj_id. Signals are text patterns in ProvidedCHO description, date and
-- dc:type values; they are candidates for the dispatch, not a classifier. 2026-12-03.
WITH v AS (
  SELECT sector, obj_id, property, lower(label) AS l FROM statements
  WHERE class = 'ProvidedCHO' AND property IN ('description', 'date', 'dcType', 'format', 'title') AND label IS NOT NULL
), sig AS (
  SELECT sector, obj_id, CASE
    WHEN property IN ('description','date') AND l LIKE '%(gebrauch)%' THEN 'use marks "(Gebrauch)" (posted, stamped, written on)'
    WHEN property IN ('description','date') AND regexp_matches(l, '\((eigentumswechsel|besessen|verkauft|gekauft|erworben|provenienz)\)') THEN 'provenance event "(Eigentumswechsel)", "(Besessen)" etc.'
    WHEN property IN ('description','format') AND regexp_matches(l, '\b(exlibris|ex libris|stempel|besitzvermerk|widmung|signiert|handschriftliche[rn]? (vermerk|eintrag))') THEN 'owner or copy marks (Exlibris, Stempel, Widmung, signiert)'
    WHEN property IN ('description','format') AND regexp_matches(l, '\b(beschädigt|fehlstelle|restauriert|zustand)\b') THEN 'condition (beschädigt, Fehlstelle, restauriert, Zustand)'
    WHEN property = 'dcType' AND regexp_matches(l, '^(handschrift|autograph|autograf|manuskript|brief|zeichnung|aquarell|gemälde)') THEN 'unique-object dc:type (Handschrift, Autograph, Brief, Zeichnung …)'
  END AS signal
  FROM v
)
SELECT sector, signal, count(DISTINCT obj_id) AS n_records, min(obj_id) AS example_obj_id
FROM sig WHERE signal IS NOT NULL
GROUP BY ALL ORDER BY signal, sector;
