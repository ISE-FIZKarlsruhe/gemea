-- sammlung_holder_values: bracket texts in values of the portal view field flex_mus_neu_450 "Sammlung", e.g.
-- Run with --root data/analysis.
-- bracket = every "(...)" part (kind 'round') and every "[...]" part (kind 'square') of a value, trimmed;
-- trailing = the part ends the value. is_holder_role = the text is a holder or custody role
-- (verwalter|eigentümer|leihgeber|besitzer|depositum|dauerleihgabe|leihgabe|stifter|schenkung|ankauf|owner|lender).
-- Rows: sector x kind x bracket text (sector NULL = all), with values, records and 2 example values; only bracket
-- texts with at least 5 values in the row are kept.
-- sector is grouped as text (DuckDB perfect-hash aggregate error on GROUPING SETS, 2026-12-12).
WITH v AS (
    SELECT DISTINCT sector::VARCHAR AS sector, obj_id, trim(value) AS val
    FROM record_fields
    WHERE block = 'view' AND field_key = 'flex_mus_neu_450' AND nullif(trim(value), '') IS NOT NULL
),
b AS (
    SELECT sector, obj_id, val, 'round' AS kind, trim(unnest(regexp_extract_all(val, '\(([^()]*)\)', 1))) AS txt FROM v
    UNION ALL
    SELECT sector, obj_id, val, 'square', trim(unnest(regexp_extract_all(val, '\[([^\[\]]*)\]', 1))) FROM v
),
bt AS (
    SELECT *, CASE kind WHEN 'round' THEN regexp_matches(val, '\(' || regexp_escape(txt) || '\)\s*$')
                        ELSE regexp_matches(val, '\[' || regexp_escape(txt) || '\]\s*$') END AS is_trailing
    FROM b WHERE txt <> ''
),
agg AS (
    SELECT sector, kind, txt, count(*) AS n_values, count(DISTINCT obj_id) AS n_records,
           count(*) FILTER (WHERE is_trailing) AS n_values_trailing,
           list(DISTINCT val)[1:2] AS ex
    FROM bt GROUP BY GROUPING SETS ((sector, kind, txt), (kind, txt))
)
SELECT a.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = a.sector), 'All') AS sector_label,
       kind, txt AS bracket_text,
       regexp_matches(lower(txt), 'verwalter|eigentümer|leihgeber|besitzer|depositum|dauerleihgabe|leihgabe|stifter|schenkung|ankauf|owner|lender') AS is_holder_role,
       n_values, n_records, n_values_trailing, array_to_string(ex, ' | ') AS examples
FROM agg a WHERE n_values >= 5
ORDER BY a.sector::BIGINT NULLS FIRST, n_values DESC, txt;
