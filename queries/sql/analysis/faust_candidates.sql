-- faust_candidates: every object whose ProvidedCHO title contains "faust" or "mefistofele",
-- one row per object with sector, media type, titles, dc:type, agents (with GND ids), dates
-- and subjects. Candidate list for picking Goethe-Faust example objects per sector
-- (edition, archival object, adaptation, commentary); not a count of Faust objects.
WITH hits AS (
    SELECT DISTINCT obj_id
    FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'title'
      AND (label ILIKE '%faust%' OR label ILIKE '%mefistofele%')
),
agg AS (
    SELECT s.obj_id,
        string_agg(DISTINCT s.label, ' | ') FILTER (s.property = 'title') AS title,
        string_agg(DISTINCT s.label, ' | ') FILTER (s.property IN ('type', 'dcType')) AS dc_type,
        string_agg(DISTINCT s.property || '=' || coalesce(s.label, '') || ' <' || coalesce(s.target_uri, '') || '>', ' | ')
            FILTER (s.property IN ('creator', 'contributor', 'dcPublisher')) AS agents,
        string_agg(DISTINCT s.label, ' | ') FILTER (s.property IN ('issued', 'date', 'created')) AS dates,
        string_agg(DISTINCT coalesce(s.label, '') || ' <' || coalesce(s.target_uri, '') || '>', ' | ')
            FILTER (s.property IN ('subject', 'dcTermsSubject')) AS subjects,
        bool_or(s.target_uri LIKE '%d-nb.info/gnd/118540238') AS goethe_gnd
    FROM statements s JOIN hits USING (obj_id)
    WHERE s.class = 'ProvidedCHO'
    GROUP BY s.obj_id
)
SELECT o.sector, o.mediatype, o.edm_type, o.hierarchy_type, o.provider_id, o.dataset_label,
       a.obj_id, a.goethe_gnd, a.title, a.dc_type, a.agents, a.dates, a.subjects
FROM agg a JOIN objects o USING (obj_id)
ORDER BY o.sector, o.mediatype, a.title
