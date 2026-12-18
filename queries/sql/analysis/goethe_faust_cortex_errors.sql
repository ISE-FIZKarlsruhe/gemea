-- goethe_faust_cortex_errors: records and values affected by each countable CORTEX defect (value defects of the
-- Run with --root data/analysis_goethe_faust: the root is the subset, so no id filter; n_records = all objects
-- in the root. Rules as in ddb_issue_counts.sql, faust_quality_samples.sql, lido_alias_event_types.sql:
--   CORTEX-03 dcTermSubject typo     ProvidedCHO values under the misspelt key dcTermSubject
--   CORTEX-05 concatenated URIs      one resource value holds several URIs (rule of concatenated_uris.sql)
--   CORTEX-07 GND prefix without ID  resource is the bare GND namespace http(s)://d-nb.info/gnd(/)
--   CORTEX-08 space in URI           target or node URI with a blank inside (concatenations are CORTEX-05)
--   CORTEX-12 GND http and https     GND URI written with https (http is the common form)
--   CORTEX-18 LIDO alias type URIs   Event hasType is a LIDO alias URI (eventType/<word>) instead of the
--                                    concept URI lidoNNNNN; aliases from data/reference/lido-event-types.csv
-- Not counted: CORTEX-01 occuredAt typo and CORTEX-24 day-count index dates (every Event / record by
-- construction), CORTEX-20 repeated value in one literal (pattern cannot tell defect from genuine repetition),
-- CORTEX-09 dcPublisher key (a naming improvement, not an error), CORTEX-11, CORTEX-13, CORTEX-21 (no rule yet),
-- CORTEX-22 century offset in time-span (run century_timespan_offset.sql with the same --root: the subset has no
-- ProvidedCHO created literal; the century texts are in the view field, which that query reads).
-- Run from the gemea folder (relative path to data/reference).
WITH lido AS (
    SELECT trim(a) AS alias_uri
    FROM (SELECT unnest(string_split(aliases, ' | ')) AS a
          FROM read_csv('data/reference/lido-event-types.csv', header = true) WHERE aliases IS NOT NULL)
),
hits AS (
    SELECT 'CORTEX-03' AS defect, 'dcTermSubject typo' AS label, obj_id
    FROM statements WHERE class = 'ProvidedCHO' AND property = 'dcTermSubject'
    UNION ALL
    SELECT 'CORTEX-05', 'concatenated URIs', obj_id
    FROM statements
    WHERE target_uri LIKE 'http%http%'
      AND regexp_matches(target_uri, '^https?://.+https?://')
      AND NOT regexp_matches(regexp_extract(target_uri, '^(https?://.+?)([\s;,|]*)https?://', 1), '[?=]')
      AND regexp_matches(regexp_extract(target_uri, '^(https?://.+?)([\s;,|]*)https?://', 1), '[0-9X]/?$')
    UNION ALL
    SELECT 'CORTEX-07', 'GND prefix without ID', obj_id
    FROM statements WHERE regexp_matches(target_uri, '^https?://d-nb\.info/gnd/?$')
    UNION ALL
    SELECT 'CORTEX-08', 'space in URI', obj_id
    FROM (SELECT obj_id, coalesce(target_uri, node_uri) AS u FROM statements)
    WHERE u LIKE 'http%' AND trim(u) LIKE '% %'
      AND NOT regexp_matches(u, '^https?://.+https?://')
    UNION ALL
    SELECT 'CORTEX-12', 'GND http and https', obj_id
    FROM statements WHERE target_uri LIKE 'https://d-nb.info/gnd/_%'
    UNION ALL
    SELECT 'CORTEX-18', 'LIDO alias type URIs', s.obj_id
    FROM statements s SEMI JOIN lido l ON l.alias_uri = s.target_uri
    WHERE s.class = 'Event' AND s.property = 'hasType'
),
defects(defect, label) AS (
    VALUES ('CORTEX-03', 'dcTermSubject typo'), ('CORTEX-05', 'concatenated URIs'),
           ('CORTEX-07', 'GND prefix without ID'), ('CORTEX-08', 'space in URI'),
           ('CORTEX-12', 'GND http and https'), ('CORTEX-18', 'LIDO alias type URIs')
),
total AS (SELECT count(*) AS n_records FROM objects)
SELECT d.defect, d.label,
       count(DISTINCT h.obj_id) AS n_records_affected,
       t.n_records,
       round(100.0 * count(DISTINCT h.obj_id) / t.n_records, 2) AS pct_records,
       count(h.obj_id) AS n_values,
       min(h.obj_id) AS example_obj
FROM defects d
CROSS JOIN total t
LEFT JOIN hits h USING (defect)
GROUP BY d.defect, d.label, t.n_records
ORDER BY n_records_affected DESC, d.defect
