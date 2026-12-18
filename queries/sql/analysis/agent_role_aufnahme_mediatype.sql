-- agent_role_aufnahme_mediatype: records with the role string "Aufnahme", per digitisation flag x sector x media
-- type, for the dispatch Image -> rdaw:P10056 "has photographer agent of work", Audio / Video ->
-- rdae:P20052 "has recordist agent"; dispatch_target names where a row would go, "outside" = neither.
-- Role string = one parenthesised part of an agent name, equal to the string, as in agent_role_by_string.sql,
-- on both paths: ProvidedCHO creator / contributor (name from the Agent prefLabel where the value links one) and
-- hasMet -> Event -> P11_had_participant. One row per combination; each record counts once (its dc:type values
-- are joined into one string, "(none)" without), so n_records adds up to the records with the string.
-- For the agent-role dispatch.
-- digitisation: with_digitalisierung = every Aufnahme name of the record also carries "(Digitalisierung)";
-- without = none does; both = the record has names of either kind.
WITH agent_names AS (
    SELECT obj_id, node_uri, min(label) AS label FROM statements
    WHERE class = 'Agent' AND property = 'prefLabel' AND label IS NOT NULL GROUP BY ALL
),
names AS (
    SELECT s.sector, s.obj_id, coalesce(a.label, s.label) AS nm
    FROM statements s LEFT JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')
    UNION ALL
    SELECT s.sector, s.obj_id, a.label
    FROM statements s JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'Event' AND s.property = 'P11_had_participant'
),
parts AS (
    SELECT sector, obj_id, nm, trim(p) AS part
    FROM (SELECT sector, obj_id, nm, unnest(regexp_extract_all(nm, '\(([^()]*)\)', 1)) AS p
          FROM names WHERE nm LIKE '%(%)%')
),
dc_types AS (
    SELECT obj_id, string_agg(DISTINCT label, ' | ' ORDER BY label) AS dc_types
    FROM statements WHERE class = 'ProvidedCHO' AND property = 'dcType' AND label IS NOT NULL
    GROUP BY obj_id
),
recs AS (
    SELECT sector, obj_id,
           CASE WHEN bool_and(nm LIKE '%(Digitalisierung)%') THEN 'with_digitalisierung'
                WHEN NOT bool_or(nm LIKE '%(Digitalisierung)%') THEN 'without'
                ELSE 'both' END AS digitisation
    FROM parts WHERE part = 'Aufnahme' GROUP BY ALL
)
SELECT r.digitisation, r.sector, sl.sector_label, o.mediatype, m.mediatype_label,
       CASE o.mediatype WHEN 2 THEN 'rdaw:P10056 has photographer agent of work' WHEN 1 THEN 'rdae:P20052 has recordist agent'
                        WHEN 5 THEN 'rdae:P20052 has recordist agent' ELSE 'outside' END AS dispatch_target,
       count(*) AS n_records
FROM recs r JOIN objects o ON o.sector = r.sector AND o.obj_id = r.obj_id
LEFT JOIN sector_labels sl ON sl.sector = r.sector
LEFT JOIN mediatype_labels m ON m.mediatype = o.mediatype
GROUP BY ALL
ORDER BY r.digitisation, r.sector, n_records DESC
