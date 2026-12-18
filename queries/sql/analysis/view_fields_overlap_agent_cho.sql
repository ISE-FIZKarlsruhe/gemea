-- view_fields_overlap_agent_cho: for the "d edm_none" records of view_fields_overlap_agent.sql (records with a
-- (wer) view value, flex_mus_neu_110, but no Event P11_had_participant statement), is the (wer) agent under ProvidedCHO
-- All sectors (Museum holds 1,555,040 of the 1,575,331 d records). Run with --root data/analysis.
-- Unit = one (wer) content value of a d record. name = the value without its trailing "( … )" role part and without a
-- leading "Xxx:" prefix (e.g. "Herausgeber: "), lower case, whitespace collapsed; inner brackets such as "(1802)" or
-- "(DKG)" stay, as in the Agent labels. role = that trailing bracket's text when it has a letter, lower case.
-- A CHO agent statement = ProvidedCHO creator / contributor / dcPublisher with a label (its own text, or the target
-- node's prefLabel for a link). "matches" = label equals the name, label contains the name, or the name contains the
-- label (label at least 8 characters; e.g. name "jacobs, emil (1802), 1817-1866" vs label "jacobs, emil (1802)").
-- Categories (first match wins; name at least 3 characters):
--   cho_linked        a CHO agent statement that is a link (has target_uri) that matches the name
--   cho_text_same     a literal CHO agent statement whose normalised label equals the name
--   cho_text_partial  a literal CHO agent statement that matches otherwise (containment either way)
--   agent_node_only   [added after the first run] no CHO match, but an edm:Agent node prefLabel of the record
--                     matches the name (Museum d records carry Agent nodes that neither an Event
--                     nor the CHO points to)
--   none              no such statement or node (also: name shorter than 3 characters)
-- role_in_cho = the role text occurs in the matching CHO label, or for agent_node_only in an Agent prefLabel of the
-- record (counted for values with a role).
-- Extra: records_view_iri_eq_cho_iri = records where a (wer) resource leaf equals a CHO agent target_uri.
-- Values are distinct per record. Examples: 3 obj_ids (lowest hash). sector grouped as text.
WITH p11 AS MATERIALIZED (
    SELECT DISTINCT obj_id FROM statements WHERE class = 'Event' AND property = 'P11_had_participant'
),
wer AS MATERIALIZED (
    SELECT DISTINCT r.obj_id, trim(r.value) AS val, r.json_path LIKE '%.content' AS is_content
    FROM record_fields r ANTI JOIN p11 USING (obj_id)
    WHERE r.block = 'view' AND r.field_key = 'flex_mus_neu_110' AND nullif(trim(r.value), '') IS NOT NULL
),
v AS MATERIALIZED (
    SELECT obj_id, val,
           trim(regexp_replace(lower(regexp_replace(regexp_replace(val, '\s*\([^()]*[[:alpha:]][^()]*\)\s*$', ''),
                '^[[:alpha:] ]{2,40}:\s*', '')), '\s+', ' ', 'g')) AS name,
           nullif(lower(trim(regexp_extract(val, '\(([^()]*[[:alpha:]][^()]*)\)\s*$', 1))), '') AS role
    FROM wer WHERE is_content
),
cho AS MATERIALIZED (
    SELECT s.obj_id, s.target_uri IS NOT NULL AS is_link, s.target_uri,
           regexp_replace(lower(trim(s.label)), '\s+', ' ', 'g') AS norm
    FROM statements s SEMI JOIN (SELECT DISTINCT obj_id FROM wer) w ON w.obj_id = s.obj_id
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor', 'dcPublisher')
      AND (s.label IS NOT NULL OR s.target_uri IS NOT NULL)
),
agent AS MATERIALIZED (
    SELECT DISTINCT s.obj_id, regexp_replace(lower(trim(s.label)), '\s+', ' ', 'g') AS norm
    FROM statements s SEMI JOIN (SELECT DISTINCT obj_id FROM wer) w ON w.obj_id = s.obj_id
    WHERE s.class = 'Agent' AND s.property = 'prefLabel' AND s.label IS NOT NULL
),
am AS (
    SELECT v.obj_id, v.val, bool_or(a.norm = v.name OR contains(a.norm, v.name) OR (length(a.norm) >= 8 AND contains(v.name, a.norm))) AS hit_agent,
           bool_or(v.role IS NOT NULL AND contains(a.norm, v.role)) AS role_hit_agent
    FROM v JOIN agent a ON a.obj_id = v.obj_id
    WHERE length(v.name) >= 3
    GROUP BY v.obj_id, v.val
),
m AS (
    SELECT v.obj_id, v.val,
           bool_or(c.is_link AND (c.norm = v.name OR contains(c.norm, v.name) OR (length(c.norm) >= 8 AND contains(v.name, c.norm)))) AS hit_link,
           bool_or(NOT c.is_link AND c.norm = v.name) AS hit_same,
           bool_or(NOT c.is_link AND (contains(c.norm, v.name) OR (length(c.norm) >= 8 AND contains(v.name, c.norm)))) AS hit_partial,
           bool_or(v.role IS NOT NULL AND contains(c.norm, v.role)
                   AND (c.norm = v.name OR contains(c.norm, v.name) OR (length(c.norm) >= 8 AND contains(v.name, c.norm)))) AS role_hit
    FROM v JOIN cho c ON c.obj_id = v.obj_id
    WHERE length(v.name) >= 3 AND c.norm IS NOT NULL
    GROUP BY v.obj_id, v.val
),
cls AS (
    SELECT o.sector::VARCHAR AS sector, v.obj_id, v.role IS NOT NULL AS has_role,
           CASE WHEN m.hit_link THEN 'cho_linked' WHEN m.hit_same THEN 'cho_text_same'
                WHEN m.hit_partial THEN 'cho_text_partial'
                WHEN am.hit_agent THEN 'agent_node_only' ELSE 'none' END AS category,
           CASE WHEN m.hit_link OR m.hit_same OR m.hit_partial THEN coalesce(m.role_hit, false)
                ELSE coalesce(am.hit_agent AND am.role_hit_agent, false) END AS role_in_cho
    FROM v JOIN objects o USING (obj_id)
    LEFT JOIN m ON m.obj_id = v.obj_id AND m.val = v.val
    LEFT JOIN am ON am.obj_id = v.obj_id AND am.val = v.val
),
iri AS (
    SELECT o.sector::VARCHAR AS sector, count(DISTINCT w.obj_id) AS n
    FROM wer w JOIN cho c ON c.obj_id = w.obj_id AND c.target_uri = w.val JOIN objects o ON o.obj_id = w.obj_id
    WHERE NOT w.is_content GROUP BY GROUPING SETS ((o.sector), ())
),
agg AS (
    SELECT sector, category, count(*) AS n_values, count(DISTINCT obj_id) AS n_records,
           count(*) FILTER (WHERE has_role) AS n_with_role,
           count(*) FILTER (WHERE has_role AND role_in_cho) AS n_role_in_cho,
           list(DISTINCT obj_id ORDER BY hash(obj_id))[1:3] AS ex
    FROM cls GROUP BY GROUPING SETS ((sector, category), (category))
)
SELECT a.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = a.sector), 'All') AS sector_label,
       category, n_values, round(100.0 * n_values / sum(n_values) OVER (PARTITION BY a.sector), 2) AS pct_values,
       n_records, n_with_role, n_role_in_cho,
       round(100.0 * n_role_in_cho / nullif(n_with_role, 0), 2) AS pct_role_in_cho,
       i.n AS records_view_iri_eq_cho_iri,
       array_to_string(ex, ' ') AS example_obj_ids
FROM agg a LEFT JOIN iri i ON i.sector IS NOT DISTINCT FROM a.sector
ORDER BY a.sector::BIGINT NULLS FIRST, n_values DESC;
