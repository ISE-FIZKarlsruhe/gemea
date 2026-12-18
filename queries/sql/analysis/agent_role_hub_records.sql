-- agent_role_hub_records: records per role-specific mocho agent hub and sector, for the v1.1 cut of
-- data-bearing role hubs (mocho freeze 2026-12-02; WEMI alignment asked for a saved count).
-- A role string is a parenthesised part of an agent name on the shortcut path (ProvidedCHO creator /
-- contributor), parsed as in agent_role_by_string.sql. The string -> hub map is inline below, taken from
-- lookup_agent_role.csv does not exist yet. Strings not in the map are not counted.
-- member_level: level of the RDA member the string targets. Under transform Decision 26 an rdam role always
-- finds its node (the MOCHO object), so only rdaw / rdae / rdai roles ever fall back to the hub; the
-- column fallback_to_hub says which hubs receive data through the fallback.
-- Zeichner is not mapped: only its map-signal records go to the cartographer hub
-- (agent_role_zeichner_map_signal); Inventor is open (artist vs designer) and not mapped.
-- Rows: one per hub x sector (records = distinct records with at least one mapped string), plus sector 0
-- = all sectors.
WITH role_map(role_string, sector, hub, member, member_level) AS (
    VALUES
    ('fotografische aufnahme', NULL, 'hasPhotographer', 'rdaw:P10056', 'rdaw'),
    ('fotograf',               NULL, 'hasPhotographer', 'rdaw:P10056', 'rdaw'),
    ('fotograf*in',            NULL, 'hasPhotographer', 'rdaw:P10056', 'rdaw'),
    ('fotograf/in',            NULL, 'hasPhotographer', 'rdaw:P10056', 'rdaw'),
    ('fotografin',             NULL, 'hasPhotographer', 'rdaw:P10056', 'rdaw'),
    ('aufnahme',               NULL, 'hasPhotographer', 'rdaw:P10056', 'rdaw'),
    ('maler',                  NULL, 'hasArtist',       'rdaw:P10058', 'rdaw'),
    ('künstler',               NULL, 'hasArtist',       'rdaw:P10058', 'rdaw'),
    ('künstler/in',            NULL, 'hasArtist',       'rdaw:P10058', 'rdaw'),
    ('freskomaler',            NULL, 'hasArtist',       'rdaw:P10058', 'rdaw'),
    ('bildhauer',              NULL, 'hasSculptor',     'rdaw:P10202', 'rdaw'),
    ('bildhauer, stukkateur',  NULL, 'hasSculptor',     'rdaw:P10202', 'rdaw'),
    ('autor',                  NULL, 'hasAuthor',       'rdaw:P10061', 'rdaw'),
    ('verfasser',              NULL, 'hasAuthor',       'rdaw:P10061', 'rdaw'),
    ('kartograph',             NULL, 'hasCartographer', 'rdaw:P10052', 'rdaw'),
    ('kartenzeichner',         NULL, 'hasCartographer', 'rdaw:P10052', 'rdaw'),
    ('architekt',              NULL, 'hasArchitect',    'rdaw:P10062', 'rdaw'),
    ('entwurf',                NULL, 'hasDesigner',     'rdaw:P10051', 'rdaw'),
    ('entwerfer',              NULL, 'hasDesigner',     'rdaw:P10051', 'rdaw'),
    ('auftrag',                NULL, 'hasCommissioner', 'rdaw:P10287', 'rdaw'),
    ('auftraggeber',           NULL, 'hasCommissioner', 'rdaw:P10287', 'rdaw'),
    ('stifter',                5,    'hasCommissioner', 'rdaw:P10287', 'rdaw'),
    ('münzherr',               NULL, 'hasIssuer',       'rdaw:P10046', 'rdaw'),
    ('herausgeber',            NULL, 'hasEditor',       'rdae:P20330', 'rdae'),
    ('herausgeberin',          NULL, 'hasEditor',       'rdae:P20330', 'rdae'),
    ('eigentümer/in',          NULL, 'hasOwner',        'rdai:P40021', 'rdai'),
    ('vorbesitzer',            NULL, 'hasFormerOwner',  'rdai:P40019', 'rdai'),
    ('stifter',                6,    'hasFormerOwner',  'rdai:P40019', 'rdai'),
    ('widmungsempfänger',      NULL, 'hasDedicatee',    'rdaw:P10069', 'rdaw'),
    ('dedikator',              NULL, 'hasDedicator',    'rdaw:P10048', 'rdaw'),
    ('verlag',                 NULL, 'hasPublisher',    'rdam:P30083', 'rdam'),
    ('verleger',               NULL, 'hasPublisher',    'rdam:P30083', 'rdam'),
    ('atelier/verlag',         NULL, 'hasPublisher',    'rdam:P30083', 'rdam'),
    ('verlag, herausgeber',    NULL, 'hasPublisher',    'rdam:P30083', 'rdam')
),
agent_names AS (
    SELECT obj_id, node_uri, min(label) AS label
    FROM statements WHERE class = 'Agent' AND property = 'prefLabel' AND label IS NOT NULL
    GROUP BY ALL
),
shortcut_names AS (
    SELECT s.sector, s.obj_id, coalesce(a.label, s.label) AS nm
    FROM statements s LEFT JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')
),
parts AS (
    SELECT DISTINCT sector, obj_id, lower(trim(p)) AS part
    FROM (SELECT sector, obj_id, unnest(regexp_extract_all(nm, '\(([^()]*)\)', 1)) AS p
          FROM shortcut_names WHERE nm LIKE '%(%)%')
    WHERE trim(p) <> ''
),
hub_records AS (
    SELECT DISTINCT p.sector, p.obj_id, m.hub, m.member, m.member_level
    FROM parts p
    JOIN role_map m ON m.role_string = p.part AND (m.sector IS NULL OR m.sector = p.sector)
),
per_sector AS (
    SELECT hub, member, member_level, sector, count(DISTINCT obj_id) AS n_records
    FROM hub_records GROUP BY ALL
),
all_sectors AS (
    SELECT hub, member, member_level, 0 AS sector, count(DISTINCT obj_id) AS n_records
    FROM hub_records GROUP BY ALL
)
SELECT r.hub, r.member, r.member_level,
       r.member_level <> 'rdam' AS fallback_to_hub,
       r.sector, coalesce(l.sector_label, 'All sectors') AS sector_label, r.n_records
FROM (SELECT * FROM per_sector UNION ALL SELECT * FROM all_sectors) r
LEFT JOIN sector_labels l ON l.sector = r.sector
ORDER BY r.sector = 0 DESC, r.n_records DESC, r.hub, r.sector
