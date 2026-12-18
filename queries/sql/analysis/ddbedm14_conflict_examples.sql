-- ddbedm14_conflict_examples: example records for the DDBEDM-14 conflict case.
-- Same paths, name tokens and agreement tests as ddbedm14_conflict.sql (copied CTEs, keep in step). Lists every agent
-- are conflicts, then the 15 other conflict records with the fewest agent values (most readable), by obj_id.
-- Per value: path, property, event node and its hasType (LIDO label from data/reference/lido-event-types.csv),
-- value kind, target (literal: empty; else internal node or external IRI), name, name tokens.
-- Run with --root data/analysis_goethe_faust (or data/analysis).
WITH
agent_names AS (
    SELECT obj_id, node_uri, min(label) AS label
    FROM statements WHERE class = 'Agent' AND property = 'prefLabel' AND label IS NOT NULL
    GROUP BY obj_id, node_uri
),
met AS (
    SELECT obj_id, target_uri AS event_node FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'hasMet' AND target_uri IS NOT NULL
),
paths AS (
    SELECT s.sector::INTEGER AS sector, s.obj_id, 's' AS path, s.target_uri AS target, coalesce(a.label, s.label) AS nm
    FROM statements s LEFT JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')
    UNION ALL
    SELECT p.sector::INTEGER, p.obj_id, 'c', p.target_uri, coalesce(a.label, p.label)
    FROM statements p
    SEMI JOIN met m ON m.obj_id = p.obj_id AND m.event_node = p.node_uri
    LEFT JOIN agent_names a ON a.obj_id = p.obj_id AND a.node_uri = p.target_uri
    WHERE p.class = 'Event' AND p.property = 'P11_had_participant'
),
keyed AS (
    SELECT DISTINCT sector, obj_id, path, target, lower(trim(nm)) AS raw_name,
           -- some values carry several IRIs run together ("http://d-nb.info/gnd/118540238http://d-nb.info/gnd/…")
           string_split(regexp_replace(coalesce(target, ''), '(.)(https?://)', '\1 \2', 'g'), ' ') AS targets,
           list_distinct(list_filter(
               string_split(regexp_replace(regexp_replace(replace(strip_accents(lower(coalesce(nm, ''))), 'ß', 'ss'), '\([^)]*\)|\[[^\]]*\]', ' ', 'g'),
                                           '[^\p{L}\p{N}]+', ' ', 'g'), ' '), x -> x <> '')) AS toks
    FROM paths
),
agree AS (
    SELECT DISTINCT s.obj_id
    FROM keyed s JOIN keyed c ON c.obj_id = s.obj_id AND c.path = 'c'
    WHERE s.path = 's' AND ((s.target IS NOT NULL AND list_contains(s.targets, c.target))
                          OR (len(s.toks) > 0 AND len(c.toks) > 0
                              AND (list_has_all(s.toks, c.toks) OR list_has_all(c.toks, s.toks)))
                          OR (s.raw_name <> '' AND s.raw_name = c.raw_name))
),
per_record AS (
    SELECT k.sector, k.obj_id, bool_or(k.path = 's') AS has_s, bool_or(k.path = 'c') AS has_c,
           bool_or(a.obj_id IS NOT NULL) AS agrees
    FROM keyed k LEFT JOIN agree a ON a.obj_id = k.obj_id
    GROUP BY k.sector, k.obj_id
),
ex(example, obj_id) AS (VALUES
    ('ex01', 'NEL6FUWBOR4IGNBIWEITW63XM7TWO46L'), ('ex02', 'P5QFMJZ33ZZ2NSSRBAH2LJOCHXRN6PCW'),
    ('ex03', 'GJAFP4CEYCQ6MSM54ENC67MHRC44JRLW'), ('ex04', 'KV77BQLXSZIHTQQ7XI7HBYF3TCAX2GXF'),
    ('ex05', 'P7ETLZKG7UFBRFPMJY3ILURO4TDGMPCO'), ('ex06', 'YUHB35CBB6X6EQECCN2MY2P3SG5XRSBK'),
    ('ex07', '7NBEMRVLI5TBCFODES5X22QRYHRTO6AI')
),
conflicts AS (
    SELECT obj_id, count(*) AS n_values FROM per_record JOIN keyed USING (sector, obj_id)
    WHERE has_s AND has_c AND NOT agrees GROUP BY obj_id
),
picked AS (
    SELECT * FROM (
        SELECT c.obj_id, e.example, c.n_values,
               row_number() OVER (ORDER BY e.example IS NULL, e.example, c.n_values, c.obj_id) AS pick
        FROM conflicts c LEFT JOIN ex e USING (obj_id)
    ) WHERE example IS NOT NULL OR pick <= (SELECT count(*) FROM conflicts JOIN ex USING (obj_id)) + 15
),
vals AS (
    SELECT s.obj_id, s.sector::INTEGER AS sector, 'shortcut' AS path, s.property, NULL AS event_node, s.value_kind,
           s.target_uri AS target, coalesce(a.label, s.label) AS name
    FROM statements s SEMI JOIN picked p ON p.obj_id = s.obj_id
    LEFT JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')
    UNION ALL
    SELECT p.obj_id, p.sector::INTEGER, 'event', 'hasMet > P11_had_participant', p.node_uri, p.value_kind,
           p.target_uri, coalesce(a.label, p.label)
    FROM statements p SEMI JOIN picked k ON k.obj_id = p.obj_id
    SEMI JOIN met m ON m.obj_id = p.obj_id AND m.event_node = p.node_uri
    LEFT JOIN agent_names a ON a.obj_id = p.obj_id AND a.node_uri = p.target_uri
    WHERE p.class = 'Event' AND p.property = 'P11_had_participant'
),
ev_type AS (
    SELECT s.obj_id, s.node_uri, min(s.target_uri) AS type_uri FROM statements s SEMI JOIN picked p ON p.obj_id = s.obj_id
    WHERE s.class = 'Event' AND s.property = 'hasType' GROUP BY s.obj_id, s.node_uri
),
lido AS (SELECT uri, notation, label_en FROM read_csv('data/reference/lido-event-types.csv', header = true)),
titles AS (
    SELECT s.obj_id, min(s.label) AS title FROM statements s SEMI JOIN picked p ON p.obj_id = s.obj_id
    WHERE s.class = 'ProvidedCHO' AND s.property = 'title' GROUP BY s.obj_id
)
SELECT p.pick, p.example, v.obj_id, t.title, v.sector, v.path, v.property, v.event_node,
       coalesce(l.notation || ' ' || l.label_en, et.type_uri) AS event_type, v.value_kind, v.target, v.name,
       array_to_string(list_distinct(list_filter(string_split(regexp_replace(regexp_replace(replace(strip_accents(lower(coalesce(v.name, ''))), 'ß', 'ss'),
           '\([^)]*\)|\[[^\]]*\]', ' ', 'g'), '[^\p{L}\p{N}]+', ' ', 'g'), ' '), x -> x <> '')), ' ') AS name_tokens,
       'https://www.deutsche-digitale-bibliothek.de/item/' || v.obj_id AS ddb_link
FROM vals v JOIN picked p USING (obj_id)
LEFT JOIN titles t USING (obj_id)
LEFT JOIN ev_type et ON et.obj_id = v.obj_id AND et.node_uri = v.event_node
LEFT JOIN lido l ON l.uri = et.type_uri
ORDER BY p.pick, v.path DESC, v.property, v.name
