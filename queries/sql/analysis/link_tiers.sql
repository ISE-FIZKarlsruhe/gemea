-- link_tiers: tiers of the agent, place and concept labels for the link table of props-mapping Decision 20
-- (sprint-01 draft 14, gemea #18), and what the table would resolve among the literal-only agent values.
-- Run with --root data/analysis (full corpus) or data/analysis_goethe_faust.
-- Label source: the node's own prefLabel (class Agent, Place, Concept), never a creator / contributor literal.
-- Valid URI (Decision 20 guards): about starts http(s)://, has no whitespace, holds no second scheme
--   (concatenated, same pattern as the CORTEX-05 shape) and is not a bare authority prefix (CORTEX-07).
-- URI normalised for counting: https -> http, trailing '/' dropped.
-- Tier per (class, label): T1 = exactly one normalised valid URI in the corpus; T4 = more than one.
--   Labels only on nodes without a valid URI are not in either tier.
-- section 'tier': per class and tier: labels, of them GND / DDB organisation / other.
-- section 'occurrence': ProvidedCHO creator / contributor / dcPublisher values without a resource (value_kind
--   literal) or with a bare GND prefix as resource, per sector and property, by the Agent tier of
--   key 'exact' = trim(label) and key 'brackets_dropped' = label with every "(...)" and "[...]" removed.
WITH node_label AS (
    SELECT class, trim(label) AS label,
           regexp_replace(regexp_replace(node_uri, '^https://', 'http://'), '/$', '') AS uri_norm,
           node_uri
    FROM statements
    WHERE class IN ('Agent', 'Place', 'Concept') AND property = 'prefLabel'
      AND nullif(trim(label), '') IS NOT NULL
      AND regexp_matches(node_uri, '^https?://\S+$')
      AND NOT regexp_matches(node_uri, '^https?://.*[^/=?&]https?://')
      AND NOT regexp_matches(node_uri, '^https?://d-nb\.info/gnd/?$')
),
tiers AS (
    SELECT class, label, count(DISTINCT uri_norm) AS n_uris, min(uri_norm) AS uri_norm
    FROM node_label GROUP BY class, label
),
agent_tier AS (
    SELECT label, CASE WHEN n_uris = 1 THEN 'T1' ELSE 'T4' END AS tier FROM tiers WHERE class = 'Agent'
),
occ AS (
    SELECT sector, obj_id, property,
           CASE WHEN value_kind = 'literal' THEN 'literal' ELSE 'bare_gnd' END AS value_form,
           trim(label) AS key_exact,
           trim(regexp_replace(regexp_replace(label, '\s*[\(\[][^\)\]]*[\)\]]', '', 'g'), '\s+', ' ', 'g')) AS key_br
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('creator', 'contributor', 'dcPublisher')
      AND nullif(trim(label), '') IS NOT NULL
      AND (value_kind = 'literal' OR regexp_matches(target_uri, '^https?://d-nb\.info/gnd/?$'))
),
occ_keys AS (
    SELECT sector, obj_id, property, value_form, 'exact' AS key_kind, key_exact AS k FROM occ
    UNION ALL
    SELECT sector, obj_id, property, value_form, 'brackets_dropped', key_br FROM occ
)
SELECT 'tier' AS section, NULL::INTEGER AS sector, NULL AS sector_label, class, NULL AS property, NULL AS value_form,
       NULL AS key_kind, CASE WHEN n_uris = 1 THEN 'T1' ELSE 'T4' END AS tier,
       count(*) AS n_labels,
       count(*) FILTER (WHERE uri_norm LIKE 'http://d-nb.info/gnd/%') AS n_labels_gnd,
       count(*) FILTER (WHERE uri_norm LIKE 'http://www.deutsche-digitale-bibliothek.de/organization/%') AS n_labels_ddborg,
       NULL::BIGINT AS n_values, NULL::BIGINT AS n_records
FROM tiers GROUP BY class, n_uris = 1
UNION ALL
SELECT 'occurrence', o.sector, l.sector_label, 'Agent', o.property, o.value_form, o.key_kind,
       coalesce(t.tier, 'unresolved'), NULL, NULL, NULL, count(*), count(DISTINCT o.obj_id)
FROM occ_keys o LEFT JOIN agent_tier t ON t.label = o.k LEFT JOIN sector_labels l USING (sector)
GROUP BY o.sector, l.sector_label, o.property, o.value_form, o.key_kind, coalesce(t.tier, 'unresolved')
ORDER BY section DESC, class, sector, property, value_form, key_kind, tier;
