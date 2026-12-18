-- s2_no_creator_share: share of Library (sector 2) records without dc:creator and without any agent, on all records
-- and on content records only, to check the SWIB 2023 figure (59.27 % of 5,658,431 records without agents) for
-- Run with --root data/analysis.
-- Field present = a ProvidedCHO statement with cortex key creator / contributor / dcPublisher (dc:publisher) and a
-- non-empty label or target_uri; records with no such statement, or only empty values, count as "without".
-- Content records = all records except the non-content hierarchy types (htype_labels.htype_label_de) Abschnitt,
-- Annotation, Eintrag, Index, Inhaltsverzeichnis, Kapitel, Vorwort, Widmung; records without a hierarchy type stay in.
-- Agents are direct ProvidedCHO values only, not Event participants (hasMet).
WITH s2 AS (
    SELECT o.obj_id,
           coalesce(h.htype_label_de, '') NOT IN ('Abschnitt', 'Annotation', 'Eintrag', 'Index',
               'Inhaltsverzeichnis', 'Kapitel', 'Vorwort', 'Widmung') AS is_content
    FROM objects o LEFT JOIN htype_labels h USING (hierarchy_type)
    WHERE o.sector = 2
),
agent AS (
    SELECT obj_id, bool_or(property = 'creator') AS has_creator, true AS has_agent
    FROM statements
    WHERE sector = 2 AND class = 'ProvidedCHO' AND property IN ('creator', 'contributor', 'dcPublisher')
      AND (nullif(trim(label), '') IS NOT NULL OR nullif(trim(target_uri), '') IS NOT NULL)
    GROUP BY obj_id
),
rec AS (
    SELECT s.obj_id, s.is_content, coalesce(a.has_creator, false) AS has_creator, coalesce(a.has_agent, false) AS has_agent
    FROM s2 s LEFT JOIN agent a USING (obj_id)
),
agg AS (
    SELECT count(*) AS n_all,
           count(*) FILTER (WHERE NOT has_creator) AS n_all_no_creator,
           count(*) FILTER (WHERE NOT has_agent) AS n_all_no_agent,
           count(*) FILTER (WHERE is_content) AS n_content,
           count(*) FILTER (WHERE is_content AND NOT has_creator) AS n_content_no_creator,
           count(*) FILTER (WHERE is_content AND NOT has_agent) AS n_content_no_agent
    FROM rec
)
SELECT row, base, field_missing, n_total, n_without, round(100.0 * n_without / n_total, 2) AS pct_without FROM (
    SELECT 1 AS row, 'all sector 2 records' AS base, 'dc:creator' AS field_missing, n_all AS n_total, n_all_no_creator AS n_without FROM agg
    UNION ALL SELECT 2, 'all sector 2 records', 'any agent (dc:creator, dc:contributor, dc:publisher)', n_all, n_all_no_agent FROM agg
    UNION ALL SELECT 3, 'content records (non-content htypes excluded)', 'dc:creator', n_content, n_content_no_creator FROM agg
    UNION ALL SELECT 4, 'content records (non-content htypes excluded)', 'any agent (dc:creator, dc:contributor, dc:publisher)', n_content, n_content_no_agent FROM agg
) ORDER BY row;
