-- agent_link_precision_sample_labels: precision sample for the draft 14 `agent link table` gate, drawn per distinct
-- name: companion of agent_link_precision_sample.sql (per value, gemea 9316e95),
-- same scope, inputs and seed; see that file's header for scope, key and GND name sources.
-- Draw (seed 20261216): eligible labels (link_key) are ranked by hash('20261216|' || link_key); each label keeps one
--   value (smallest hash of seed|obj_id|property|label|uri); walking the ranking, a label whose value sits in a record
--   already taken by a better-ranked label is skipped (at most one value per record); the first 100 labels are kept.
--   Labels are drawn uniformly, not proportional to form (Goethe-Faust has only gnd_number T1 values).
-- Per label: gf_label_values / gf_label_records = eligible Goethe-Faust values and records of the label (for
--   weighting); label_corpus_records = link_table.n_records.
-- part = 'population': per form, eligible values, records, distinct labels; labels_skipped_record_taken.
-- Run as agent_link_precision_sample.sql (header there), with this file and
--   data/processed/link/agent_link_precision_sample_labels_goethe-faust_20261216.csv.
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
label_stats AS (
    SELECT link_key, count(*) AS gf_label_values, count(DISTINCT obj_id) AS gf_label_records
    FROM elig GROUP BY link_key
),
label_pick AS MATERIALIZED (
    SELECT e.*, hash('20261216|' || e.link_key) AS label_rank
    FROM elig e
    QUALIFY row_number() OVER (PARTITION BY e.link_key
        ORDER BY hash('20261216|' || e.obj_id || '|' || e.property || '|' || e.value_delivered || '|' || e.target_iri)) = 1
),
label_walk AS (
    SELECT *, row_number() OVER (PARTITION BY obj_id ORDER BY label_rank, link_key) AS rec_rank FROM label_pick
),
drawn AS (
    SELECT w.* EXCLUDE (rec_rank) FROM label_walk w WHERE rec_rank = 1
    QUALIFY row_number() OVER (ORDER BY label_rank, link_key) <= 100
),
skipped AS (
    SELECT count(*) AS n FROM label_walk
    WHERE rec_rank > 1 AND label_rank <= (SELECT max(label_rank) FROM drawn)
),
pop AS (
    SELECT uri_form, count(*) AS population_values, count(DISTINCT obj_id) AS population_records,
           count(DISTINCT link_key) AS population_labels
    FROM elig GROUP BY uri_form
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
       NULL::BIGINT AS label_corpus_records, NULL::BIGINT AS gf_label_values, NULL::BIGINT AS gf_label_records,
       NULL AS gnd_preferred_name, NULL AS gnd_entity_type, NULL AS gnd_source,
       population_values, population_records, population_labels, (SELECT n FROM skipped) AS labels_skipped_record_taken,
       (SELECT count(*) FROM drawn) AS sample_size, NULL AS judgement, NULL AS note
FROM pop
UNION ALL
SELECT 'sample', g.obj_id, 'https://www.deutsche-digitale-bibliothek.de/item/' || g.obj_id, g.sector, g.property,
       g.value_delivered, g.link_key, g.matched_label, g.target_iri, g.uri_form, g.label_corpus_records,
       s.gf_label_values, s.gf_label_records,
       coalesce(p.name, w.name), coalesce(p.entity, w.entity),
       CASE WHEN p.gnd_id IS NOT NULL THEN 'gnd_creator_names' WHEN w.gnd_id IS NOT NULL THEN 'gnd_work_names' END,
       NULL, NULL, NULL, NULL, NULL, '', ''
FROM gnd_id g
JOIN label_stats s USING (link_key)
LEFT JOIN gnd_person p ON p.gnd_id = g.gid
LEFT JOIN gnd_work w ON w.gnd_id = g.gid
ORDER BY part, uri_form, link_key;
