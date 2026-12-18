-- 2026-12-02;
-- A hasType target is "missed" on a record when the record's dcType has no identical target (http and https
-- d-nb.info counted as one; internal Concept nodes compared by ID, but internal IDs are per record, so they are left
-- out of the ranking). Top 10 external targets by records missed, over all sectors, with their label (most frequent
-- hasType label), records with the target under hasType, records missed, and of those how many have no dcType at all,
-- a dcType literal equal to the label (trimmed, lower-cased), or another dcType IRI; plus the sectors involved.
-- Run with --root data/analysis (or data/analysis_goethe_faust).
WITH
t AS (
    SELECT sector::INTEGER AS sector, obj_id, property, value_kind, label,
           CASE WHEN value_kind = 'literal' OR target_uri IS NULL THEN NULL
                ELSE regexp_replace(target_uri, '^https://d-nb\.info/', 'http://d-nb.info/') END AS tgt
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('dcType', 'hasType')
),
ht AS (
    SELECT DISTINCT sector, obj_id, tgt, label FROM t
    WHERE property = 'hasType' AND tgt IS NOT NULL AND value_kind <> 'node_int'
),
dc AS (SELECT obj_id, tgt, value_kind, lower(trim(label)) AS lbl FROM t WHERE property = 'dcType'),
missed AS (
    SELECT h.* FROM ht h ANTI JOIN dc d ON d.obj_id = h.obj_id AND d.tgt = h.tgt
),
missed_kind AS (
    SELECT m.sector, m.obj_id, m.tgt,
           CASE WHEN NOT EXISTS (SELECT 1 FROM dc d WHERE d.obj_id = m.obj_id) THEN 'no_dctype'
                WHEN EXISTS (SELECT 1 FROM dc d WHERE d.obj_id = m.obj_id AND d.value_kind = 'literal'
                                                 AND d.lbl = lower(trim(m.label))) THEN 'dctype_literal_same_label'
                ELSE 'dctype_other' END AS kind
    FROM missed m
),
labels AS (SELECT tgt, mode(label) AS label FROM ht GROUP BY tgt),
totals AS (SELECT tgt, count(DISTINCT obj_id) AS n_records_hastype FROM ht GROUP BY tgt),
ranked AS (
    SELECT tgt, count(DISTINCT obj_id) AS n_records_missed,
           count(DISTINCT obj_id) FILTER (WHERE kind = 'no_dctype') AS n_missed_no_dctype,
           count(DISTINCT obj_id) FILTER (WHERE kind = 'dctype_literal_same_label') AS n_missed_dctype_literal_same_label,
           count(DISTINCT obj_id) FILTER (WHERE kind = 'dctype_other') AS n_missed_dctype_other,
           string_agg(DISTINCT sector::VARCHAR, ' ' ORDER BY sector::VARCHAR) AS sectors
    FROM missed_kind GROUP BY tgt
)
SELECT row_number() OVER (ORDER BY r.n_records_missed DESC, r.tgt) AS rank, r.tgt AS target_iri, l.label,
       tt.n_records_hastype, r.n_records_missed,
       round(100.0 * r.n_records_missed / tt.n_records_hastype, 2) AS pct_missed,
       r.n_missed_no_dctype, r.n_missed_dctype_literal_same_label, r.n_missed_dctype_other, r.sectors
FROM ranked r JOIN labels l USING (tgt) JOIN totals tt USING (tgt)
ORDER BY rank
LIMIT 10
