-- ddb_issue_counts: records and values affected by each counted DDB platform defect, per sector and mapping
-- version, with all records of that sector and version as denominator; mapping_version '(all)' = sector total
-- (rows with 0 included).
-- CORTEX-03 dcTermSubject typo: ProvidedCHO values under the misspelt key dcTermSubject.
-- CORTEX-09 dcPublisher key: ProvidedCHO values under dcPublisher (dc:publisher); creator and contributor
-- have no dc prefix, so readers expecting the key publisher miss them.
-- Both are key-name defects: statements.property holds the raw cortex key, so no re-extraction is needed.
-- CORTEX-05 concatenated URIs: same definition as concatenated_uris.sql.
-- DDBEDM-06 hasMet event tokens: CHO hasMet value with no node in the record (as hasmet_events.sql).
-- DDBEDM-10 unlinked Events: Event node that no hasMet of the record points to (issue #13); Event nodes
-- without any property besides about leave no statements and are not counted.
WITH concat AS (
    SELECT sector, obj_id, count(*) AS n
    FROM statements
    WHERE target_uri LIKE 'http%http%'
      AND regexp_matches(target_uri, '^https?://.+https?://')
      AND NOT regexp_matches(regexp_extract(target_uri, '^(https?://.+?)([\s;,|]*)https?://', 1), '[?=]')
      AND regexp_matches(regexp_extract(target_uri, '^(https?://.+?)([\s;,|]*)https?://', 1), '[0-9X]/?$')
    GROUP BY ALL
),
met AS (
    SELECT sector, obj_id, target_uri, value_kind FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'hasMet' AND target_uri IS NOT NULL
),
dangling AS (
    SELECT sector, obj_id, count(*) AS n FROM met
    WHERE value_kind IN ('dangling_id', 'ext_uri') GROUP BY ALL
),
events AS (
    SELECT DISTINCT sector, obj_id, node_uri FROM statements WHERE class = 'Event' AND node_uri IS NOT NULL
),
unlinked AS (
    SELECT e.sector, e.obj_id, count(*) AS n FROM events e
    ANTI JOIN met m ON m.sector = e.sector AND m.obj_id = e.obj_id AND m.target_uri = e.node_uri
    GROUP BY ALL
),
key_variants AS (
    SELECT CASE property WHEN 'dcTermSubject' THEN 'CORTEX-03' ELSE 'CORTEX-09' END AS defect,
           sector, obj_id, count(*) AS n
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('dcTermSubject', 'dcPublisher')
    GROUP BY ALL
),
hits AS (
    SELECT * FROM key_variants
    UNION ALL SELECT 'CORTEX-05' AS defect, * FROM concat
    UNION ALL SELECT 'DDBEDM-06', * FROM dangling
    UNION ALL SELECT 'DDBEDM-10', * FROM unlinked
),
recs AS (
    SELECT sector, obj_id, coalesce(mapping_version, '(none)') AS mapping_version FROM objects
),
by_version AS (
    SELECT h.defect, r.sector, r.mapping_version,
           count(*) AS n_records_affected, sum(h.n) AS n_values, min(h.obj_id) AS example_obj
    FROM hits h JOIN recs r USING (sector, obj_id)
    GROUP BY ALL
),
version_size AS (SELECT sector, mapping_version, count(*) AS n_records FROM recs GROUP BY ALL),
sector_size AS (SELECT sector, count(*) AS n_records FROM recs GROUP BY ALL),
totals AS (
    SELECT d.defect, s.sector, '(all)' AS mapping_version,
           coalesce(sum(v.n_records_affected), 0) AS n_records_affected,
           coalesce(sum(v.n_values), 0) AS n_values, min(v.example_obj) AS example_obj, s.n_records
    FROM (VALUES ('CORTEX-03'), ('CORTEX-05'), ('DDBEDM-06'), ('CORTEX-09'), ('DDBEDM-10')) AS d(defect)
    CROSS JOIN sector_size s
    LEFT JOIN by_version v ON v.defect = d.defect AND v.sector = s.sector
    GROUP BY d.defect, s.sector, s.n_records
)
SELECT defect, sector, mapping_version, n_records_affected, n_values, n_records,
       round(100.0 * n_records_affected / n_records, 2) AS pct_records, example_obj
FROM (
    SELECT * FROM totals
    UNION ALL
    SELECT v.defect, v.sector, v.mapping_version, v.n_records_affected, v.n_values, v.example_obj, z.n_records
    FROM by_version v JOIN version_size z USING (sector, mapping_version)
)
ORDER BY defect, sector, mapping_version = '(all)' DESC, n_records_affected DESC
