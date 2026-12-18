-- NOT A DEFECT COUNT: the pattern cannot tell a defect from a genuine repetition such as
-- the film title "Europa Europa"; use it to find candidates only.
-- repeated_literal_values: literal values that consist of one segment written 2 to 5 times, separated by a
-- space, e.g. "Freies Deutsches Hochstift / Frankfurter Goethe-Museum Freies Deutsches Hochstift / …" (three
-- times one rights holder, dc:rights of EG07 Paralipomena manuscript in its API record of 2026-11-26).
-- Per sector, class and property: records and values with such a repetition, and the share of the
-- property's literal values. Only literals (value_kind = 'literal') and segments of at least 5 characters.
-- Limits: a segment repeated without a space, or with another separator (";", "|"), is not found; a value
-- that only partly repeats is not found. dc:rights of the ProvidedCHO is not in the dumps behind the
-- Parquet, so the EG07 case itself is not counted here.
WITH lit AS (
    SELECT sector, obj_id, class, property, label,
           len(list_filter([2, 3, 4, 5], k ->
               length(label) >= 11
               AND (length(label) + 1) % k = 0
               AND (length(label) + 1) // k - 1 >= 5
               AND left(repeat(left(label, (length(label) + 1) // k - 1) || ' ', k), length(label)) = label)) > 0
           AS repeated
    FROM statements
    WHERE value_kind = 'literal'
)
SELECT sector, class, property,
       count(DISTINCT obj_id) FILTER (WHERE repeated) AS records,
       count(*) FILTER (WHERE repeated) AS repeated_values,
       count(*) AS literal_values,
       round(count(*) FILTER (WHERE repeated) / count(*)::DOUBLE, 6) AS share_of_literal_values,
       any_value(left(label, 160)) FILTER (WHERE repeated) AS example
FROM lit
GROUP BY sector, class, property
HAVING count(*) FILTER (WHERE repeated) > 0
ORDER BY records DESC;
