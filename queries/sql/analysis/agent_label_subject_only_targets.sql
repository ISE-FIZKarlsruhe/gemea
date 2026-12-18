-- agent_label_subject_only_targets: for GeMeA draft 34 `agent label name order`.
-- A creator/contributor literal can be matched by prefLabel to an edm:Agent of the same record that is not a person
-- the record names as agent, e.g. MY4DAFKLDWILXLIWEEA2KRTNQJQWWBNP: creator literal "Neumann, Johann Georg" equals the
-- prefLabel of Agent http://d-nb.info/gnd/4441165-0 (a GND Work), which the record uses only as dcSubject /
-- dcTermsSubject / dcTermSubject.
-- Run with --root data/analysis (or data/analysis_goethe_faust).
-- literal value = distinct (obj_id, property, lower(trim(label))) of ProvidedCHO creator / contributor with
--   value_kind 'literal' (identical repeats in one record collapse into one value).
-- candidate Agent = Agent node whose node_uri is a GND IRI with an ID (^https?://d-nb.info/gnd/ then an ID of
--   digits, X and '-', nothing else) or a DDB organisation IRI (http://www.deutsche-digitale-bibliothek.de/organization/).
-- match = lower(trim(literal)) = lower(trim(Agent prefLabel)), same record. Exact match after trim and lower case
--   only: an approximation; inverted name order ("Johann Georg Neumann") or extra dates are not matched.
-- use of the Agent IRI in the record (http and https read as the same):
--   subject = target_uri of ProvidedCHO dcSubject, dcTermsSubject or dcTermSubject;
--   agent   = target_uri of ProvidedCHO creator, contributor or dcPublisher, or of Event P11_had_participant.
-- Columns, per sector (0 = all sectors), records and values:
--   (a) values_a / records_a       literal matches >= 1 candidate Agent;
--   (b) values_b / records_b       ... >= 1 matched Agent used as subject and never as agent (records_b = records with
--                                  at least one (b) value);
--   (c) values_c / records_c       ... >= 1 matched Agent used both as subject and as agent;
--   values_agent_only              ... >= 1 matched Agent used as agent, not as subject;
--   values_unused                  ... >= 1 matched Agent used neither way.
--   One value can fall under several of (b), (c), agent_only, unused when it matches several Agents.
--   example_a / _b / _c = smallest obj_id of the row.
WITH lit AS MATERIALIZED (
    SELECT DISTINCT sector::VARCHAR AS sector, obj_id, property, lower(trim(label)) AS name
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('creator', 'contributor') AND value_kind = 'literal'
      AND nullif(trim(label), '') IS NOT NULL
),
cand AS MATERIALIZED (
    SELECT DISTINCT a.obj_id, replace(a.node_uri, 'https://', 'http://') AS about, lower(trim(a.label)) AS name
    FROM statements a SEMI JOIN lit USING (obj_id)
    WHERE a.class = 'Agent' AND a.property = 'prefLabel' AND nullif(trim(a.label), '') IS NOT NULL
      AND (regexp_matches(a.node_uri, '^https?://d-nb\.info/gnd/[0-9X-]*[0-9X]$')
           OR a.node_uri LIKE 'http://www.deutsche-digitale-bibliothek.de/organization/%')
),
hit AS MATERIALIZED (
    SELECT l.sector, l.obj_id, l.property, l.name, c.about
    FROM lit l JOIN cand c ON c.obj_id = l.obj_id AND c.name = l.name
),
used AS (
    SELECT u.obj_id, replace(u.target_uri, 'https://', 'http://') AS about,
           bool_or(u.class = 'ProvidedCHO' AND u.property IN ('dcSubject', 'dcTermsSubject', 'dcTermSubject')) AS as_subject,
           bool_or((u.class = 'ProvidedCHO' AND u.property IN ('creator', 'contributor', 'dcPublisher'))
                   OR (u.class = 'Event' AND u.property = 'P11_had_participant')) AS as_agent
    FROM statements u SEMI JOIN (SELECT DISTINCT obj_id FROM hit) h USING (obj_id)
    WHERE u.target_uri IS NOT NULL
      AND ((u.class = 'ProvidedCHO'
            AND u.property IN ('dcSubject', 'dcTermsSubject', 'dcTermSubject', 'creator', 'contributor', 'dcPublisher'))
           OR (u.class = 'Event' AND u.property = 'P11_had_participant'))
    GROUP BY u.obj_id, replace(u.target_uri, 'https://', 'http://')
),
per_value AS (
    SELECT h.sector, h.obj_id, h.property, h.name,
           bool_or(coalesce(u.as_subject, false) AND NOT coalesce(u.as_agent, false)) AS b,
           bool_or(coalesce(u.as_subject, false) AND coalesce(u.as_agent, false)) AS c,
           bool_or(coalesce(u.as_agent, false) AND NOT coalesce(u.as_subject, false)) AS agent_only,
           bool_or(NOT coalesce(u.as_subject, false) AND NOT coalesce(u.as_agent, false)) AS unused
    FROM hit h LEFT JOIN used u ON u.obj_id = h.obj_id AND u.about = h.about
    GROUP BY h.sector, h.obj_id, h.property, h.name
)
SELECT coalesce(p.sector::BIGINT, 0) AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = p.sector), 'All') AS sector_label,
       count(*) AS values_a, count(DISTINCT obj_id) AS records_a,
       count(*) FILTER (WHERE b) AS values_b, count(DISTINCT obj_id) FILTER (WHERE b) AS records_b,
       count(*) FILTER (WHERE c) AS values_c, count(DISTINCT obj_id) FILTER (WHERE c) AS records_c,
       count(*) FILTER (WHERE agent_only) AS values_agent_only,
       count(*) FILTER (WHERE unused) AS values_unused,
       min(obj_id) AS example_a, min(obj_id) FILTER (WHERE b) AS example_b, min(obj_id) FILTER (WHERE c) AS example_c
FROM per_value p
GROUP BY GROUPING SETS ((p.sector), ())
ORDER BY sector;
