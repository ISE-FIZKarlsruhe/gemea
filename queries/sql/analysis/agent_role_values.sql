-- agent_role_values: creator / contributor values of the ProvidedCHO whose text carries a role or LIDO activity in
-- brackets, matched against config/transform/lookup_agent_role.csv, for the behavioural spec of GeMeA sprint-01
-- draft 15 (gemea #19, agent roles; comments/15-20261215.md). Run from the repo root (the lookup path is relative).
-- Value = one statement with property creator or contributor and a non-empty label ($ text).
-- Part = a "( … )" group of the label that is not date-like (same date rule as agent_role_by_string.sql).
-- value_kind: role (a part equals a lookup role_string of kind role), activity_only (no role part, a part of kind
-- activity), unmatched (non-date parts, none in the lookup), none (no non-date part).
-- role_levels: the lookup levels of the matched role strings (Work, Manifestation, Item, Expression; '' = no RDA
-- member, hub only), several when a value carries several roles or a role string has options.
-- resource: iri = target_uri is a GND IRI with an ID or a DDB organisation IRI (as build_agent_link_table.py),
-- bare_prefix = http(s)://d-nb.info/gnd/ alone, other = any other target_uri, literal = no target_uri.
-- One row per sector × property × value_kind × role_levels × resource; example = smallest obj_id.
WITH lk AS (
    SELECT role_string, kind, coalesce(level, '') AS level
    FROM read_csv('config/transform/lookup_agent_role.csv', header = true, all_varchar = true)
),
v AS (
    SELECT sector, obj_id, property, label, target_uri,
           row_number() OVER () AS vid
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('creator', 'contributor')
      AND label IS NOT NULL AND trim(label) <> ''
),
parts AS (
    SELECT vid, trim(p) AS part
    FROM (SELECT vid, unnest(regexp_extract_all(label, '\(([^()]*)\)', 1)) AS p FROM v)
    WHERE trim(p) <> '' AND NOT regexp_matches(lower(trim(p)), '^(ca\.?\s*)?[0-9][0-9 ?./\-–]*$')
),
matched AS (
    SELECT pa.vid,
           count(*) AS n_parts,
           count(*) FILTER (WHERE lk.kind = 'role') AS n_role_rows,
           count(*) FILTER (WHERE lk.kind = 'activity') AS n_activity_rows,
           string_agg(DISTINCT lk.level, '|' ORDER BY lk.level) FILTER (WHERE lk.kind = 'role') AS role_levels
    FROM parts pa LEFT JOIN lk ON lk.role_string = pa.part
    GROUP BY pa.vid
),
classified AS (
    SELECT v.sector, v.obj_id, v.property,
           CASE WHEN m.vid IS NULL THEN 'none'
                WHEN m.n_role_rows > 0 THEN 'role'
                WHEN m.n_activity_rows > 0 THEN 'activity_only'
                ELSE 'unmatched' END AS value_kind,
           coalesce(m.role_levels, '') AS role_levels,
           CASE WHEN v.target_uri IS NULL OR trim(v.target_uri) = '' THEN 'literal'
                WHEN regexp_matches(trim(v.target_uri), '^https?://d-nb\.info/gnd/?$') THEN 'bare_prefix'
                WHEN regexp_matches(trim(v.target_uri), '^https?://d-nb\.info/gnd/[0-9]+[0-9Xx]?(-[0-9Xx])?/?$')
                  OR regexp_matches(trim(v.target_uri),
                       '^https?://www\.deutsche-digitale-bibliothek\.de/organization/[A-Z2-7]{32}/?$') THEN 'iri'
                ELSE 'other' END AS resource
    FROM v LEFT JOIN matched m ON m.vid = v.vid
)
SELECT sector,
       (SELECT sector_label FROM sector_labels l WHERE l.sector = c.sector) AS sector_label,
       property, value_kind, role_levels, resource,
       count(*) AS n_values, count(DISTINCT obj_id) AS n_records, min(obj_id) AS example_obj_id
FROM classified c
GROUP BY ALL
ORDER BY sector, property, value_kind, role_levels, resource;
