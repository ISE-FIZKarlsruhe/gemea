-- counts in dctype_hastype_overlap.sql). Per record: every ProvidedCHO dcType and
-- hasType value with its value kind, target (IRI or internal Concept node) and label (the literal, or the Concept
-- node's prefLabel). Categories as in dctype_hastype_overlap.sql:
--   no_shared_both_iri  both properties have IRI or node targets, none shared (e.g. Wikidata on dc:type, GND on hasType);
--   literal_only_dc     dc:type has literals only, hasType has an IRI or node target (the IRI sits only under hasType).
-- Up to 2 records per sector x category, picked by hash(obj_id), Library first. Run with --root data/analysis_goethe_faust
-- (preferred for the slide) or data/analysis.
WITH
t AS (
    SELECT sector::INTEGER AS sector, obj_id, property, value_kind, label, target_uri,
           CASE WHEN value_kind = 'literal' OR target_uri IS NULL THEN NULL
                ELSE regexp_replace(target_uri, '^https://d-nb\.info/', 'http://d-nb.info/') END AS tgt
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('dcType', 'hasType')
),
per_rec AS (
    SELECT sector, obj_id,
           bool_or(property = 'dcType') AS has_dc, bool_or(property = 'hasType') AS has_ht,
           bool_or(property = 'dcType' AND tgt IS NOT NULL) AS dc_iri,
           bool_or(property = 'hasType' AND tgt IS NOT NULL) AS ht_iri
    FROM t GROUP BY ALL
),
shared AS (
    SELECT DISTINCT a.obj_id FROM t a JOIN t b ON b.obj_id = a.obj_id AND a.tgt = b.tgt
    WHERE a.property = 'dcType' AND b.property = 'hasType'
),
cat AS (
    SELECT p.sector, p.obj_id,
           CASE WHEN p.dc_iri AND p.ht_iri THEN 'no_shared_both_iri' WHEN NOT p.dc_iri AND p.ht_iri THEN 'literal_only_dc' END AS category
    FROM per_rec p ANTI JOIN shared s USING (obj_id)
    WHERE p.has_dc AND p.has_ht AND p.ht_iri
),
picked AS (
    SELECT * FROM (
        SELECT *, row_number() OVER (PARTITION BY sector, category ORDER BY hash(obj_id)) AS rn FROM cat
    ) WHERE rn <= 2
),
concept_labels AS (
    SELECT s.obj_id, s.node_uri, string_agg(DISTINCT s.label, ' | ') AS concept_label
    FROM statements s JOIN picked USING (obj_id)
    WHERE s.class = 'Concept' AND s.property = 'prefLabel'
    GROUP BY ALL
),
titles AS (
    SELECT s.obj_id, min(s.label) AS title FROM statements s JOIN picked USING (obj_id)
    WHERE s.class = 'ProvidedCHO' AND s.property = 'title' GROUP BY s.obj_id
)
SELECT p.category, p.sector, p.obj_id, 'https://www.deutsche-digitale-bibliothek.de/item/' || p.obj_id AS ddb_url,
       ti.title, t.property, t.value_kind, t.target_uri, coalesce(c.concept_label, t.label) AS label
FROM picked p
JOIN t USING (obj_id)
LEFT JOIN concept_labels c ON c.obj_id = t.obj_id AND c.node_uri = t.target_uri
LEFT JOIN titles ti USING (obj_id)
ORDER BY p.category, p.sector <> 2, p.sector, p.obj_id, t.property, t.target_uri
