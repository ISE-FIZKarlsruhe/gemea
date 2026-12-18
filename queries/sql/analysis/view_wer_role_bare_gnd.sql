-- view_wer_role_bare_gnd: records whose portal view field flex_mus_neu_110 "(wer)" carries a role in brackets
-- ('Kiele, Irene (Künstler/in)'), and of those, how many have a broken cortex agent link: a ProvidedCHO creator /
-- contributor whose resource is the bare GND prefix (http(s)://d-nb.info/gnd/ with no ID), and of those, how many
-- have no Agent node for that value in the record.
-- Run with --root data/analysis.
-- Role in brackets = a "(...)" part with at least one letter (dates such as '(1890-1950)' do not count).
-- No Agent node = the bare-prefix value has target_class not 'Agent' (value_kind ext_uri or a node of another class).
-- Per sector plus an 'All' row; also records with (wer) at all, and bare-prefix records without a (wer) role.
-- sector is grouped as text: as BIGINT, DuckDB's perfect-hash aggregate fails on GROUPING SETS (2026-12-12).
WITH wer AS (
    SELECT obj_id, bool_or(regexp_matches(value, '\([^()]*[[:alpha:]][^()]*\)')) AS has_role
    FROM record_fields
    WHERE block = 'view' AND field_key = 'flex_mus_neu_110' AND nullif(trim(value), '') IS NOT NULL
    GROUP BY obj_id
),
bare AS (
    SELECT obj_id, bool_or(target_class IS DISTINCT FROM 'Agent') AS no_agent_node
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('creator', 'contributor')
      AND regexp_matches(target_uri, '^https?://d-nb\.info/gnd/?$')
    GROUP BY obj_id
),
rec AS (
    SELECT o.sector::VARCHAR AS sector, o.obj_id,
           w.obj_id IS NOT NULL AS has_wer, coalesce(w.has_role, false) AS wer_role,
           b.obj_id IS NOT NULL AS bare_gnd, coalesce(b.no_agent_node, false) AS bare_no_agent
    FROM objects o LEFT JOIN wer w USING (obj_id) LEFT JOIN bare b USING (obj_id)
    WHERE w.obj_id IS NOT NULL OR b.obj_id IS NOT NULL
),
agg AS (
    SELECT sector,
           count(*) FILTER (WHERE has_wer) AS n_wer,
           count(*) FILTER (WHERE wer_role) AS n_wer_role,
           count(*) FILTER (WHERE wer_role AND bare_gnd) AS n_wer_role_bare_gnd,
           count(*) FILTER (WHERE wer_role AND bare_gnd AND bare_no_agent) AS n_wer_role_bare_gnd_no_agent,
           count(*) FILTER (WHERE bare_gnd) AS n_bare_gnd_all,
           count(*) FILTER (WHERE bare_gnd AND NOT wer_role) AS n_bare_gnd_without_wer_role
    FROM rec GROUP BY GROUPING SETS ((sector), ())
)
SELECT a.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = a.sector), 'All') AS sector_label,
       n_wer, n_wer_role, n_wer_role_bare_gnd,
       round(100.0 * n_wer_role_bare_gnd / nullif(n_wer_role, 0), 2) AS pct_role_with_bare_gnd,
       n_wer_role_bare_gnd_no_agent,
       round(100.0 * n_wer_role_bare_gnd_no_agent / nullif(n_wer_role_bare_gnd, 0), 2) AS pct_bare_without_agent_node,
       n_bare_gnd_all, n_bare_gnd_without_wer_role
FROM agg a ORDER BY a.sector::BIGINT NULLS LAST;
