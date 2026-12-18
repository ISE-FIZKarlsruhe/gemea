-- s6_part_whole_parents: parents of sector-6 isPartOf links (ProvidedCHO isPartOf to a DDB item) with more than 2
-- children, and every parent that is a musical instrument or has an instrument child; companion of s6_part_whole_signals
--. Titles = first ProvidedCHO title. Run with --root data/analysis.
WITH s6 AS (SELECT obj_id FROM objects WHERE sector = 6),
cho AS (
    SELECT s.obj_id, s.property, s.value_kind, s.target_uri, lower(coalesce(s.label, '')) AS lab
    FROM statements s JOIN s6 USING (obj_id)
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('isPartOf', 'dcType', 'hasType', 'dcTermsSubject')
),
instr AS (
    SELECT DISTINCT obj_id FROM cho
    WHERE (property IN ('dcType', 'hasType') AND lab LIKE 'musikinstrument%')
       OR (property = 'dcTermsSubject' AND lab = 'musikinstrument')
),
part_of AS (
    SELECT DISTINCT obj_id, regexp_extract(target_uri, '/item/([A-Z0-9]+)', 1) AS parent_id
    FROM cho WHERE property = 'isPartOf' AND value_kind = 'ext_uri' AND target_uri LIKE '%deutsche-digitale-bibliothek.de/item/%'
),
titles AS (
    SELECT obj_id, min(label) AS title FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'title'
      AND obj_id IN (SELECT obj_id FROM part_of UNION SELECT parent_id FROM part_of)
    GROUP BY obj_id
),
dctype AS (
    SELECT obj_id, string_agg(DISTINCT lab, ' | ') AS dc_type FROM cho WHERE property = 'dcType' GROUP BY obj_id
),
parents AS (
    SELECT p.parent_id, count(*) AS n_children,
           count(*) FILTER (WHERE ic.obj_id IS NOT NULL) AS n_instr_children,
           bool_or(i.obj_id IS NOT NULL) AS parent_is_instr,
           arg_min(t.title, hash(p.obj_id)) AS example_child_title,
           arg_min(p.obj_id, hash(p.obj_id)) AS example_child_id
    FROM part_of p
    LEFT JOIN instr i ON i.obj_id = p.parent_id
    LEFT JOIN instr ic ON ic.obj_id = p.obj_id
    LEFT JOIN titles t ON t.obj_id = p.obj_id
    GROUP BY p.parent_id
)
SELECT row_number() OVER (ORDER BY p.parent_is_instr DESC, p.n_children DESC, p.parent_id) AS rank,
       p.parent_id, o.sector AS parent_sector, o.provider_id AS parent_provider_id, t.title AS parent_title,
       d.dc_type AS parent_dc_type, p.parent_is_instr, p.n_children, p.n_instr_children,
       p.example_child_id, p.example_child_title
FROM parents p
LEFT JOIN objects o ON o.obj_id = p.parent_id
LEFT JOIN titles t ON t.obj_id = p.parent_id
LEFT JOIN dctype d ON d.obj_id = p.parent_id
WHERE p.n_children > 2 OR p.parent_is_instr OR p.n_instr_children > 0
ORDER BY rank;
