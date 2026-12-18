-- cortex08_blank_kinds: what the `CORTEX-08 space in URI` rule of cortex_errors_by_version.sql matches, per sector,
-- class.property and kind. Run with --root data/analysis.
-- Hit rule (unchanged): u = coalesce(target_uri, node_uri); u LIKE 'http%' AND trim(u) LIKE '% %'
--   AND NOT regexp_matches(u, '^https?://.+https?://'). "Blank" = the space character (what LIKE '% %' and trim see).
-- kind on t = trim(u):
--   id_repeated          exactly one blank, the first token ends with '/' || second token
--                        (e.g. http://www.bildindex.de/bilder/d/fm625372 fm625372)
--   gnd_text             the first token is a GND IRI (d-nb.info/gnd/<id>), the rest something else
--                        (e.g. http://d-nb.info/gnd/118738933 (Person Ö)); a repeated GND ID is id_repeated
--   gnd_prefix_text      the first token starts with d-nb.info/gnd/ but has no valid ID (empty, or e.g. "GND"):
--                        http://d-nb.info/gnd/GND 136586481
--   link_one_blank       other, exactly one blank
--   link_several_blanks  other, several blanks
--   trailing_only        NOT a CORTEX-08 hit: u has blanks only at its start or end (trim removes them); listed to
--                        show that the rule leaves them out
-- Columns: values (statements), distinct values, records, pct_edge_blank = share of values that also have a
-- leading/trailing blank (u <> trim(u)); one example obj_id and value (lowest hash).
WITH s AS (
    SELECT sector, obj_id, class || '.' || property AS class_property, coalesce(target_uri, node_uri) AS u
    FROM statements
    WHERE coalesce(target_uri, node_uri) LIKE 'http%' AND coalesce(target_uri, node_uri) LIKE '% %'
),
k AS (
    SELECT sector, obj_id, class_property, u, trim(u) AS t,
           length(trim(u)) - length(replace(trim(u), ' ', '')) AS n_blank,
           split_part(trim(u), ' ', 1) AS tok1, split_part(trim(u), ' ', 2) AS tok2
    FROM s
),
c AS (
    SELECT *,
           CASE WHEN t NOT LIKE '% %' THEN 'trailing_only'
                WHEN regexp_matches(u, '^https?://.+https?://') THEN NULL
                WHEN n_blank = 1 AND tok2 <> '' AND suffix(tok1, '/' || tok2) THEN 'id_repeated'
                WHEN regexp_matches(tok1, '^https?://d-nb\.info/gnd/[0-9X-]+/?$') THEN 'gnd_text'
                WHEN regexp_matches(tok1, '^https?://d-nb\.info/gnd/') THEN 'gnd_prefix_text'
                WHEN n_blank = 1 THEN 'link_one_blank'
                ELSE 'link_several_blanks' END AS kind
    FROM k
)
SELECT c.sector, l.sector_label, class_property, kind, kind <> 'trailing_only' AS cortex08_hit,
       count(*) AS n_values, count(DISTINCT u) AS n_distinct, count(DISTINCT obj_id) AS n_records,
       round(100.0 * count(*) FILTER (WHERE u <> t) / count(*), 2) AS pct_edge_blank,
       arg_min(obj_id, hash(obj_id || u)) AS ex_obj_id, arg_min(u, hash(obj_id || u)) AS ex_value
FROM c LEFT JOIN sector_labels l USING (sector)
WHERE kind IS NOT NULL
GROUP BY c.sector, l.sector_label, class_property, kind
ORDER BY cortex08_hit DESC, n_values DESC;
