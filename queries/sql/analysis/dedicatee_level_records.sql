-- dedicatee_level_records: one row per sector 2 (Library) record with a dedicatee agent, with the signals that
-- tell a dedication of the work (rdaw:P10069 "has dedicatee agent of work") from one of the copy
-- (rdai:P40025 "has dedicatee agent of item"); base list for the sample in
-- Dedicatee record: a ProvidedCHO creator / contributor / dcPublisher value or an Agent prefLabel matches
-- widmungsempf | widmungsnehm | widmungsträger | dedikationsempf | dedicatee (case-insensitive), which covers
-- "(Widmungsempfänger)", "[Widmungsempfänger]", "WidmungsempfängerIn", "Widmungsempf.".
-- Signals: display fields of the portal view (flex_mus_neu_300 Beschriftung = inscription, flex_mus_neu_210
-- Bezug (was) = subject, flex_bibl_006 Erschienen = publication statement); copy_words = words that point to
-- one copy (Widmungsexemplar, handschriftlich, eigenh., Autograph, Provenienz, Exlibris, Stempel, Geschenk,
-- Zueignung, Exemplar) anywhere in the title or a non-agent display field; title_recurs = other records in any
-- sector with the same title key (lower case, letters and digits only, first 80 characters);
-- recurs_same_dedicatee = of those, records whose agent values carry the same dedicatee name key.
WITH ded_pat AS (SELECT '(?i)widmungsempf|widmungsnehm|widmungsträger|dedikationsempf|dedicatee' AS p),
agent_vals AS (
    SELECT obj_id, label FROM statements
    WHERE sector = 2 AND label IS NOT NULL
      AND ((class = 'ProvidedCHO' AND property IN ('creator', 'contributor', 'dcPublisher'))
           OR (class = 'Agent' AND property = 'prefLabel'))
),
ded AS (
    SELECT obj_id, min(label) AS dedicatee_label
    FROM agent_vals, ded_pat WHERE regexp_matches(label, ded_pat.p) GROUP BY obj_id
),
ded_keys AS (
    -- name key of the dedicatee: brackets and their content dropped, first token (family name) lower case
    SELECT obj_id, dedicatee_label,
           lower(regexp_extract(regexp_replace(regexp_replace(dedicatee_label, '[\(\[<][^\)\]>]*[\)\]>]', ' ', 'g'),
               '(?i)widmungsempf[\p{L}]*\.?\]?', ' ', 'g'), '([\p{L}]{3,})', 1)) AS ded_key
    FROM ded
),
other_agents AS (
    SELECT a.obj_id,
           count(DISTINCT a.label) FILTER (WHERE NOT regexp_matches(a.label, p.p)) AS n_other_agents,
           bool_or(regexp_matches(a.label, '(?i)dedikator|widmende|dedicator')) AS has_dedicator,
           string_agg(DISTINCT a.label, ' ; ') FILTER (WHERE NOT regexp_matches(a.label, p.p)) AS other_agents
    FROM agent_vals a SEMI JOIN ded d USING (obj_id), ded_pat p GROUP BY a.obj_id
),
titles AS (
    SELECT obj_id, min(label) AS title FROM statements
    WHERE sector = 2 AND class = 'ProvidedCHO' AND property = 'title' AND obj_id IN (SELECT obj_id FROM ded)
    GROUP BY obj_id
),
types AS (
    SELECT obj_id, string_agg(DISTINCT label, ' ; ') AS object_type FROM statements
    WHERE sector = 2 AND class = 'ProvidedCHO' AND property IN ('hasType', 'dcType') AND label IS NOT NULL
      AND obj_id IN (SELECT obj_id FROM ded)
    GROUP BY obj_id
),
view AS (
    SELECT obj_id,
           string_agg(value, ' | ') FILTER (WHERE field_key = 'flex_mus_neu_300') AS inscription,
           string_agg(value, ' | ') FILTER (WHERE field_key = 'flex_mus_neu_210') AS subject_what,
           string_agg(value, ' | ') FILTER (WHERE field_key IN ('flex_mus_neu_130', 'flex_bibl_006')) AS date_text,
           string_agg(value, ' | ') FILTER (WHERE field_key IN ('flex_mus_neu_060', 'flex_bibl_009', 'flex_arch_012')) AS technique_extent,
           string_agg(value, ' | ') FILTER (WHERE field_key NOT IN ('flex_mus_neu_110', 'flex_bibl_002', 'flex_arch_014')) AS all_text
    FROM record_fields
    WHERE sector = 2 AND block = 'view' AND usage = 'display' AND obj_id IN (SELECT obj_id FROM ded)
    GROUP BY obj_id
),
tkey AS (
    SELECT obj_id, left(regexp_replace(lower(title), '[^\p{L}\p{N}]+', '', 'g'), 80) AS k FROM titles
),
all_titles AS (
    SELECT DISTINCT obj_id, left(regexp_replace(lower(label), '[^\p{L}\p{N}]+', '', 'g'), 80) AS k
    FROM statements WHERE class = 'ProvidedCHO' AND property = 'title' AND label IS NOT NULL
),
recur AS (
    SELECT t.obj_id, count(DISTINCT a.obj_id) AS title_recurs
    FROM tkey t JOIN all_titles a ON a.k = t.k AND a.obj_id <> t.obj_id AND length(t.k) >= 15
    GROUP BY t.obj_id
),
recur_agents AS (
    SELECT t.obj_id, count(DISTINCT s.obj_id) AS recurs_same_dedicatee,
           string_agg(DISTINCT s.sector::VARCHAR, ';') AS recur_sectors
    FROM tkey t
    JOIN all_titles a ON a.k = t.k AND a.obj_id <> t.obj_id AND length(t.k) >= 15
    JOIN ded_keys dk ON dk.obj_id = t.obj_id
    JOIN statements s ON s.obj_id = a.obj_id
        AND ((s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')) OR (s.class = 'Agent' AND s.property = 'prefLabel'))
        AND regexp_matches(s.label, (SELECT p FROM ded_pat))
        AND contains(lower(s.label), dk.ded_key)
    GROUP BY t.obj_id
)
SELECT o.obj_id,
       'https://www.deutsche-digitale-bibliothek.de/item/' || o.obj_id AS ddb_link,
       o.provider_id, o.dataset_label, o.source_record_type,
       coalesce(o.hierarchy_type, '') AS hierarchy_type, m.mediatype_label,
       ty.object_type, t.title, dk.dedicatee_label, dk.ded_key,
       oa.n_other_agents, coalesce(oa.has_dedicator, false) AS has_dedicator, oa.other_agents,
       v.date_text, try_cast(regexp_extract(v.date_text, '(1[0-9]{3})', 1) AS INTEGER) AS year,
       v.technique_extent,
       v.inscription IS NOT NULL AS has_inscription, v.inscription,
       coalesce(regexp_matches(lower(v.subject_what), '(^|\| )widmung'), false) AS subject_widmung,
       v.subject_what,
       regexp_extract(lower(coalesce(t.title, '') || ' ' || coalesce(v.all_text, '')),
           '(widmungsexemplar|handschriftl[\p{L}]*|eigenh\.?[\p{L}]*|autograph[\p{L}]*|provenienz|exlibris|ex libris|stempel|geschenk|zueignung|exemplar)', 1) AS copy_word,
       regexp_matches(lower(coalesce(v.all_text, '')), 'electronic reproduction|digitalisierung') AS digitised_print_note,
       coalesce(r.title_recurs, 0) AS title_recurs,
       coalesce(ra.recurs_same_dedicatee, 0) AS recurs_same_dedicatee, ra.recur_sectors
FROM objects o
JOIN ded_keys dk USING (obj_id)
LEFT JOIN mediatype_labels m USING (mediatype)
LEFT JOIN titles t USING (obj_id)
LEFT JOIN types ty USING (obj_id)
LEFT JOIN other_agents oa USING (obj_id)
LEFT JOIN view v USING (obj_id)
LEFT JOIN recur r USING (obj_id)
LEFT JOIN recur_agents ra USING (obj_id)
WHERE o.sector = 2
ORDER BY o.provider_id, o.obj_id
