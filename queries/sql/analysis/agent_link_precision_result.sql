-- agent_link_precision_result: result of the draft 14 `agent link table` precision gate (props-mapping Decision 20),
-- Input:  data/processed/link/agent_link_precision_sample_labels_goethe-faust_20261216_judged.csv (part = 'sample').
-- Output: per judgement and per key kind (exact = the delivered value equals the link key; brackets_dropped = the
--   key lost bracketed text), the number of sampled names and the Goethe-Faust values they carry (gf_label_values).
-- Run:    duckdb -csv -c ".read queries/sql/analysis/agent_link_precision_result.sql" > data/processed/link/agent_link_precision_result_goethe-faust_20261216.csv
--         (or the venv's duckdb module), from the gemea root.
WITH s AS (
    SELECT coalesce(judgement, '') AS judgement,
           CASE WHEN trim(value_delivered) = matched_label THEN 'exact' ELSE 'brackets_dropped' END AS key_kind,
           CAST(gf_label_values AS INTEGER) AS gf_values
    FROM read_csv_auto('data/processed/link/agent_link_precision_sample_labels_goethe-faust_20261216_judged.csv',
                       all_varchar = true)
    WHERE part = 'sample'
)
SELECT judgement, key_kind, count(*) AS names, sum(gf_values) AS gf_values
FROM s
GROUP BY ALL
UNION ALL
SELECT judgement, 'all', count(*), sum(gf_values) FROM s GROUP BY ALL
ORDER BY key_kind, judgement;
