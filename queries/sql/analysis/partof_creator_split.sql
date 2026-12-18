-- partof_creator_split: is dc:creator empty for secondary objects (records with dcterms:isPartOf), per sector,
-- with records without isPartOf as baseline. Run with --root data/analysis.
-- isPartOf = a ProvidedCHO statement with cortex key 'isPartOf' and a non-empty label or target_uri; partof_kind splits
-- these into ddb_item (ext_uri to a DDB /item/), other_uri and literal (often a collection or series name, not a parent).
-- creator = a ProvidedCHO statement with cortex key 'creator' (dc:creator) and a non-empty label or target_uri.
-- Not counted: parts that only reach their parent via hierarchyType / the PhysicalThing tree (sectors 1 and 2).
-- Output: one row per sector x part_status (part = has isPartOf, kind 'any' plus each kind; not_part = baseline),
-- with up to 3 example obj_ids of parts that do have a creator.
WITH partof AS (
    SELECT obj_id,
           CASE WHEN value_kind = 'ext_uri' AND target_uri LIKE '%deutsche-digitale-bibliothek.de/item/%' THEN 'ddb_item'
                WHEN target_uri IS NOT NULL AND target_uri <> '' THEN 'other_uri'
                ELSE 'literal' END AS kind
    FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'isPartOf'
      AND (nullif(trim(label), '') IS NOT NULL OR nullif(trim(target_uri), '') IS NOT NULL)
),
part_rec AS (
    SELECT obj_id, min(kind) AS kind FROM partof GROUP BY obj_id   -- one kind per record: ddb_item < literal < other_uri
),
creator AS (
    SELECT DISTINCT obj_id FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'creator'
      AND (nullif(trim(label), '') IS NOT NULL OR nullif(trim(target_uri), '') IS NOT NULL)
),
rec AS (
    SELECT o.sector, o.obj_id,
           CASE WHEN p.obj_id IS NULL THEN 'not_part' ELSE 'part' END AS part_status,
           coalesce(p.kind, '-') AS partof_kind,
           c.obj_id IS NOT NULL AS has_creator
    FROM objects o
    LEFT JOIN part_rec p USING (obj_id)
    LEFT JOIN creator c USING (obj_id)
),
agg AS (
    SELECT sector, part_status, coalesce(partof_kind, 'any') AS partof_kind,
           count(*) AS n_records,
           count(*) FILTER (WHERE NOT has_creator) AS n_creator_empty,
           count(*) FILTER (WHERE has_creator) AS n_creator_nonempty,
           string_agg(obj_id, ' ' ORDER BY obj_id) FILTER (WHERE has_creator AND part_status = 'part' AND rn <= 3) AS examples_part_with_creator
    FROM (SELECT *, row_number() OVER (PARTITION BY sector, part_status, has_creator ORDER BY hash(obj_id)) AS rn FROM rec)
    GROUP BY GROUPING SETS ((sector, part_status), (sector, part_status, partof_kind))
)
SELECT a.sector, (SELECT sector_label FROM sector_labels l WHERE l.sector = a.sector) AS sector_label,
       a.part_status, a.partof_kind, a.n_records, a.n_creator_empty, a.n_creator_nonempty,
       round(100.0 * a.n_creator_nonempty / a.n_records, 2) AS pct_creator_nonempty,
       a.examples_part_with_creator
FROM agg a
WHERE NOT (a.part_status = 'not_part' AND a.partof_kind = '-')
ORDER BY a.sector, a.part_status DESC, a.partof_kind = 'any' DESC, a.partof_kind;
