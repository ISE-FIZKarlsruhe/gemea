-- cortex_errors_by_version: records and values affected by each countable CORTEX defect (value defects of the
-- of objects.mapping_version before the dot: 2, 4, 5, 6; NULL → '(none)', as in ddb_issue_counts_by_major.sql).
-- Long format, one row per defect × sector × major; every cell of objects appears, 0-hit cells included.
-- Totals: sector = 0 is all sectors, major = '(all)' all versions; (0, '(all)') is the grand total.
-- n_records = all objects of that sector × major (denominator from objects); n_values = defective values;
-- example_obj = the smallest affected obj_id.
-- Hit rules verbatim from goethe_faust_cortex_errors.sql:
--   CORTEX-03 dcTermSubject typo     ProvidedCHO values under the misspelt key dcTermSubject
--   CORTEX-05 concatenated URIs      one resource value holds several URIs (rule of concatenated_uris.sql)
--   CORTEX-07 GND prefix without ID  resource is the bare GND namespace http(s)://d-nb.info/gnd(/)
--   CORTEX-08 space in URI           target or node URI with a blank inside (concatenations are CORTEX-05)
--   CORTEX-12 GND http and https     GND URI written with https (http is the common form)
--   CORTEX-18 LIDO alias type URIs   Event hasType is a LIDO alias URI (eventType/<word>) instead of the
--                                    concept URI lidoNNNNN; aliases from data/reference/lido-event-types.csv
-- Not counted (reasons in goethe_faust_cortex_errors.sql): CORTEX-01, -09, -11, -13, -20, -21, -22, -24.
-- Limits: a record counts once per defect however many values it has; a record whose obj_id is missing from
-- objects drops out (inner join). sector = 0 is used for the totals, so on a root with a sector=0 folder
-- (records without a sparte Concept) the totals would mix with it; the Goethe-Faust root has none (2026-11-29).
-- Run with --root data/analysis or --root data/analysis_goethe_faust, from the gemea folder (relative path to
-- data/reference).
WITH lido AS (
    SELECT trim(a) AS alias_uri
    FROM (SELECT unnest(string_split(aliases, ' | ')) AS a
          FROM read_csv('data/reference/lido-event-types.csv', header = true) WHERE aliases IS NOT NULL)
),
hits AS (
    SELECT 'CORTEX-03' AS defect, sector, obj_id
    FROM statements WHERE class = 'ProvidedCHO' AND property = 'dcTermSubject'
    UNION ALL
    SELECT 'CORTEX-05', sector, obj_id
    FROM statements
    WHERE target_uri LIKE 'http%http%'
      AND regexp_matches(target_uri, '^https?://.+https?://')
      AND NOT regexp_matches(regexp_extract(target_uri, '^(https?://.+?)([\s;,|]*)https?://', 1), '[?=]')
      AND regexp_matches(regexp_extract(target_uri, '^(https?://.+?)([\s;,|]*)https?://', 1), '[0-9X]/?$')
    UNION ALL
    SELECT 'CORTEX-07', sector, obj_id
    FROM statements WHERE regexp_matches(target_uri, '^https?://d-nb\.info/gnd/?$')
    UNION ALL
    SELECT 'CORTEX-08', sector, obj_id
    FROM (SELECT sector, obj_id, coalesce(target_uri, node_uri) AS u FROM statements)
    WHERE u LIKE 'http%' AND trim(u) LIKE '% %'
      AND NOT regexp_matches(u, '^https?://.+https?://')
    UNION ALL
    SELECT 'CORTEX-12', sector, obj_id
    FROM statements WHERE target_uri LIKE 'https://d-nb.info/gnd/_%'
    UNION ALL
    SELECT 'CORTEX-18', s.sector, s.obj_id
    FROM statements s SEMI JOIN lido l ON l.alias_uri = s.target_uri
    WHERE s.class = 'Event' AND s.property = 'hasType'
),
per_obj AS (
    SELECT defect, sector, obj_id, count(*) AS n_values FROM hits GROUP BY ALL
),
obj AS (
    -- joined on hash(obj_id): an 8-byte key keeps the 27.5 M-row build side within a few GB (string key ran out
    -- of memory at 4GB); a collision among 27.5 M ids has a probability of about 2e-5
    SELECT hash(obj_id) AS h, sector, coalesce(split_part(mapping_version, '.', 1), '(none)') AS major FROM objects
),
fine AS (
    SELECT p.defect, o.sector, o.major,
           count(*) AS n_records_affected, sum(p.n_values) AS n_values, min(p.obj_id) AS example_obj
    FROM per_obj p JOIN obj o ON o.h = hash(p.obj_id) AND o.sector = p.sector
    GROUP BY ALL
),
-- totals rolled up from the small fine table (a record sits in one sector × major cell, so sums are exact)
cells AS (
    SELECT * FROM fine
    UNION ALL
    SELECT defect, sector, '(all)', sum(n_records_affected), sum(n_values), min(example_obj) FROM fine GROUP BY ALL
    UNION ALL
    SELECT defect, 0, major, sum(n_records_affected), sum(n_values), min(example_obj) FROM fine GROUP BY ALL
    UNION ALL
    SELECT defect, 0, '(all)', sum(n_records_affected), sum(n_values), min(example_obj) FROM fine GROUP BY ALL
),
size_fine AS (SELECT sector, major, count(*) AS n_records FROM obj GROUP BY ALL),
size AS (
    SELECT * FROM size_fine
    UNION ALL SELECT sector, '(all)', sum(n_records) FROM size_fine GROUP BY ALL
    UNION ALL SELECT 0, major, sum(n_records) FROM size_fine GROUP BY ALL
    UNION ALL SELECT 0, '(all)', sum(n_records) FROM size_fine
),
defects(defect, label) AS (
    VALUES ('CORTEX-03', 'dcTermSubject typo'), ('CORTEX-05', 'concatenated URIs'),
           ('CORTEX-07', 'GND prefix without ID'), ('CORTEX-08', 'space in URI'),
           ('CORTEX-12', 'GND http and https'), ('CORTEX-18', 'LIDO alias type URIs')
)
SELECT d.defect, d.label, s.sector, s.major,
       coalesce(c.n_records_affected, 0) AS n_records_affected,
       s.n_records,
       round(100.0 * coalesce(c.n_records_affected, 0) / s.n_records, 2) AS pct_records,
       coalesce(c.n_values, 0) AS n_values,
       c.example_obj
FROM defects d
CROSS JOIN size s
LEFT JOIN cells c ON c.defect = d.defect AND c.sector = s.sector AND c.major = s.major
ORDER BY d.defect, s.sector, s.major
