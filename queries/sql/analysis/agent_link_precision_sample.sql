-- agent_link_precision_sample: precision sample for the draft 14 `agent link table` gate (props-mapping Decision 20
-- "Precision check", l.490; spec comments/14-20261215.md l.39; gemea #18).
-- 2026-12-16.
-- Per-value logic of queries/sql/link/link_table_resolution.sql (gemea dbdc305, branch feat/18-agent-link-table),
-- restricted to what the v2.0 run uses:
--   values   ProvidedCHO creator / contributor with value_kind 'literal' (name only, no resource), Goethe-Faust subset;
--   key      brackets_dropped (G1): every "(...)" and "[...]" removed, whitespace collapsed, trimmed;
--   result   T1 (key is a label of lt.link_table);
--   uri_form link_table.uri_form in ('gnd_number', 'ddb_org') (DEFAULT_LINK_FORMS; gnd_hyphen is off).
-- Sample: 100 values, at most one per record, proportional across the two forms (largest share rounded, the other
--   form gets the rest). Fixed seed 20261216: per record one eligible value is kept (smallest hash of
--   seed|obj_id|property|label|uri), then per form the values with the smallest hash of seed|obj_id are drawn.
--   hash() is DuckDB 1.4.4's 64-bit hash, so the draw is reproducible with that version.
-- part = 'population': per form, eligible values and records (before the one-per-record step) and the sample size.
-- part = 'sample': the 100 rows with an empty judgement (correct / wrong / unsure) and note.
-- GND names: gemea data/gnd/parquet/gnd_creator_names.parquet (GND IDs that are creators of GND works, with entity and
--   preferred name; built 2026-11-08) and gnd_work_names.parquet + gnd_work_classes.parquet (GND works); a target
--   outside both files gets no GND name (gnd_source = NULL). Not a full GND: an empty name is not a wrong link.
-- Run from the gemea repo root (catalog views are not used; the link table is attached as lt):
--   .venv/bin/python -c "import duckdb,sys; c=duckdb.connect(); c.execute(f\"ATTACH '{sys.argv[2]}' AS lt (READ_ONLY)\");
--     c.execute(f\"CREATE VIEW statements AS SELECT * FROM read_parquet('{sys.argv[1]}/statements/**/*.parquet', hive_partitioning = true)\");
--     c.sql(open(sys.argv[3]).read()).write_csv(sys.argv[4])" data/analysis_goethe_faust
--     data/analysis/agent_link_table_20261215_mac.duckdb queries/sql/analysis/agent_link_precision_sample.sql
--     data/processed/link/agent_link_precision_sample_goethe-faust_20261216.csv
WITH occ AS (
    SELECT sector, obj_id, property, label AS value_delivered,
           trim(regexp_replace(regexp_replace(label, '\s*[\(\[][^\)\]]*[\)\]]', '', 'g'), '\s+', ' ', 'g')) AS link_key
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('creator', 'contributor')
      AND value_kind = 'literal' AND nullif(trim(label), '') IS NOT NULL
),
elig AS MATERIALIZED (
    SELECT o.*, l.label AS matched_label, l.uri AS target_iri, l.uri_form, l.n_records AS label_corpus_records
    FROM occ o
    JOIN lt.link_tiers t ON t.label = o.link_key AND t.tier = 'T1'
    JOIN lt.link_table l ON l.label = o.link_key
    WHERE l.uri_form IN ('gnd_number', 'ddb_org')
),
pop AS (
    SELECT uri_form, count(*) AS population_values, count(DISTINCT obj_id) AS population_records
    FROM elig GROUP BY uri_form
),
quota AS (
    SELECT uri_form, population_values, population_records,
           CASE WHEN uri_form = (SELECT arg_max(uri_form, population_values) FROM pop)
                THEN round(100.0 * population_values / sum(population_values) OVER ())::INT END AS q
    FROM pop
),
quota2 AS (
    SELECT uri_form, population_values, population_records,
           coalesce(q, 100 - (SELECT max(q) FROM quota)) AS sample_size
    FROM quota
),
one_per_record AS (
    SELECT * FROM elig
    QUALIFY row_number() OVER (PARTITION BY obj_id
        ORDER BY hash('20261216|' || obj_id || '|' || property || '|' || value_delivered || '|' || target_iri)) = 1
),
drawn AS (
    SELECT r.* FROM one_per_record r JOIN quota2 q USING (uri_form)
    QUALIFY row_number() OVER (PARTITION BY r.uri_form ORDER BY hash('20261216|' || r.obj_id), r.obj_id) <= q.sample_size
),
gnd_id AS (
    SELECT d.*, CASE WHEN d.uri_form = 'gnd_number' THEN regexp_extract(d.target_iri, 'gnd/([^/]+)$', 1) END AS gid
    FROM drawn d
),
gnd_person AS (
    SELECT gnd_id, any_value(entity) AS entity, any_value(name) AS name
    FROM 'data/gnd/parquet/gnd_creator_names.parquet' WHERE kind = 'preferred' GROUP BY gnd_id
),
gnd_work AS (
    SELECT n.gnd_id, string_agg(DISTINCT c.class, ' | ') AS entity, any_value(n.name) AS name
    FROM 'data/gnd/parquet/gnd_work_names.parquet' n
    LEFT JOIN 'data/gnd/parquet/gnd_work_classes.parquet' c USING (gnd_id)
    WHERE n.kind = 'preferred' GROUP BY n.gnd_id
)
SELECT 'population' AS part, NULL AS obj_id, NULL AS ddb_item_link, NULL::BIGINT AS sector, NULL AS property,
       NULL AS value_delivered, NULL AS link_key, NULL AS matched_label, NULL AS target_iri, uri_form,
       NULL::BIGINT AS label_corpus_records, NULL AS gnd_preferred_name, NULL AS gnd_entity_type, NULL AS gnd_source,
       population_values, population_records, sample_size, NULL AS judgement, NULL AS note
FROM quota2
UNION ALL
SELECT 'sample', g.obj_id, 'https://www.deutsche-digitale-bibliothek.de/item/' || g.obj_id, g.sector, g.property,
       g.value_delivered, g.link_key, g.matched_label, g.target_iri, g.uri_form, g.label_corpus_records,
       coalesce(p.name, w.name), coalesce(p.entity, w.entity),
       CASE WHEN p.gnd_id IS NOT NULL THEN 'gnd_creator_names' WHEN w.gnd_id IS NOT NULL THEN 'gnd_work_names' END,
       NULL, NULL, NULL, '', ''
FROM gnd_id g
LEFT JOIN gnd_person p ON p.gnd_id = g.gid
LEFT JOIN gnd_work w ON w.gnd_id = g.gid
ORDER BY part, uri_form, obj_id;
