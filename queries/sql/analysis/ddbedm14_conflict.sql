-- definition since 2026-11-29): records where the two agent paths name different agents with no name in common, so
-- one of them is wrong or incomplete, whether or not roles are kept.
-- Paths: shortcut = ProvidedCHO creator / contributor (literal, internal Agent node or external IRI);
--        canonical = ProvidedCHO hasMet -> Event (only events the CHO's hasMet points to) -> P11_had_participant -> Agent.
-- Agreement (not a conflict) when the paths share at least one agent by either test:
--   same target: the same internal Agent node or the same external IRI (e.g. one GND IRI) on both paths; a shortcut
--   value with several IRIs run together counts each of them;
--   shared name: each name becomes a set of tokens (parts in round or square brackets dropped, lower-cased, accents stripped, ß = ss, split on
--   anything that is not a letter or digit); the names match when one token set contains the other, so word order and
--   role words outside brackets do not matter ("Fotograf*in: Elfi Hess (geboren 1921)" contains "Hess, Elfi";
--   "Schaller, Gottlob Ferdinand; Hersteller" contains "Schaller, Gottlob Ferdinand"). A linked value's name is the
--   Agent's prefLabel, else its own label; empty token sets never match, but equal raw names (trimmed,
--   lower-cased) always do, so "[Anonym]" = "[Anonym]" and "..." = "...". Looser than the sorted exact key of
--   agent_path_checks.sql (2026-11-28), which also did not require the hasMet link and had no target test: that key
--   made role words outside brackets look like conflicts. Not GND identity: "Goethe" matches any name with "goethe".
-- conflict = both paths present and neither test holds. Shares: of all records, and of records with both paths.
-- One row per sector plus sector 0 = all sectors. Run with --root data/analysis (or data/analysis_goethe_faust).
WITH
agent_names AS (
    SELECT obj_id, node_uri, min(label) AS label
    FROM statements WHERE class = 'Agent' AND property = 'prefLabel' AND label IS NOT NULL
    GROUP BY obj_id, node_uri
),
met AS (
    SELECT obj_id, target_uri AS event_node FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'hasMet' AND target_uri IS NOT NULL
),
paths AS (
    SELECT s.sector::INTEGER AS sector, s.obj_id, 's' AS path, s.target_uri AS target, coalesce(a.label, s.label) AS nm
    FROM statements s LEFT JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')
    UNION ALL
    SELECT p.sector::INTEGER, p.obj_id, 'c', p.target_uri, coalesce(a.label, p.label)
    FROM statements p
    SEMI JOIN met m ON m.obj_id = p.obj_id AND m.event_node = p.node_uri
    LEFT JOIN agent_names a ON a.obj_id = p.obj_id AND a.node_uri = p.target_uri
    WHERE p.class = 'Event' AND p.property = 'P11_had_participant'
),
keyed AS (
    SELECT DISTINCT sector, obj_id, path, target, lower(trim(nm)) AS raw_name,
           -- some values carry several IRIs run together ("http://d-nb.info/gnd/118540238http://d-nb.info/gnd/…")
           string_split(regexp_replace(coalesce(target, ''), '(.)(https?://)', '\1 \2', 'g'), ' ') AS targets,
           list_distinct(list_filter(
               string_split(regexp_replace(regexp_replace(replace(strip_accents(lower(coalesce(nm, ''))), 'ß', 'ss'), '\([^)]*\)|\[[^\]]*\]', ' ', 'g'),
                                           '[^\p{L}\p{N}]+', ' ', 'g'), ' '), x -> x <> '')) AS toks
    FROM paths
),
agree AS (
    SELECT DISTINCT s.obj_id
    FROM keyed s JOIN keyed c ON c.obj_id = s.obj_id AND c.path = 'c'
    WHERE s.path = 's' AND ((s.target IS NOT NULL AND list_contains(s.targets, c.target))
                          OR (len(s.toks) > 0 AND len(c.toks) > 0
                              AND (list_has_all(s.toks, c.toks) OR list_has_all(c.toks, s.toks)))
                          OR (s.raw_name <> '' AND s.raw_name = c.raw_name))
),
per_record AS (
    SELECT k.sector, k.obj_id, bool_or(k.path = 's') AS has_s, bool_or(k.path = 'c') AS has_c,
           bool_or(a.obj_id IS NOT NULL) AS agrees
    FROM keyed k LEFT JOIN agree a ON a.obj_id = k.obj_id
    GROUP BY k.sector, k.obj_id
),
sizes AS (SELECT sector::INTEGER AS sector, count(*) AS n_records FROM objects GROUP BY 1),
by_sector AS (
    SELECT sector,
           count(*) FILTER (WHERE has_s AND NOT has_c) AS n_only_shortcut,
           count(*) FILTER (WHERE has_c AND NOT has_s) AS n_only_canonical,
           count(*) FILTER (WHERE has_s AND has_c) AS n_both_paths,
           count(*) FILTER (WHERE has_s AND has_c AND agrees) AS n_both_agree,
           count(*) FILTER (WHERE has_s AND has_c AND NOT agrees) AS n_conflict
    FROM per_record GROUP BY sector
),
rows AS (
    SELECT z.sector, z.n_records, coalesce(b.n_only_shortcut, 0) AS n_only_shortcut,
           coalesce(b.n_only_canonical, 0) AS n_only_canonical, coalesce(b.n_both_paths, 0) AS n_both_paths,
           coalesce(b.n_both_agree, 0) AS n_both_agree, coalesce(b.n_conflict, 0) AS n_conflict
    FROM sizes z LEFT JOIN by_sector b USING (sector)
),
with_total AS (
    SELECT * FROM rows
    UNION ALL
    SELECT 0, sum(n_records), sum(n_only_shortcut), sum(n_only_canonical), sum(n_both_paths), sum(n_both_agree),
           sum(n_conflict)
    FROM rows
)
SELECT t.sector, coalesce(l.sector_label, 'All sectors') AS sector_label, t.n_records, t.n_only_shortcut,
       t.n_only_canonical, t.n_both_paths, t.n_both_agree, t.n_conflict,
       round(100.0 * t.n_conflict / t.n_records, 2) AS pct_conflict_of_records,
       round(100.0 * t.n_conflict / nullif(t.n_both_paths, 0), 2) AS pct_conflict_of_both_paths
FROM with_total t LEFT JOIN sector_labels l ON l.sector = t.sector
ORDER BY t.sector
