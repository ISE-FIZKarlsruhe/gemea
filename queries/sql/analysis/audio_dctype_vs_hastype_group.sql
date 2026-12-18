-- audio_dctype_vs_hastype_group: would the audio dispatch (layer 3, config/transform/audio_type2class.json) give the
-- of dc:type; check for audio"; also whether dc:subject is needed to tell mo: from aco:).
-- Audio = mediatype 1. Per record, each side's labels get the lookup group: A (musical carrier → mo:MusicalManifestation),
-- B or C (→ aco:AudioManifestation), "gated" (entry without a group: needs sector or topic, i.e. dc:subject), "none" (no
-- value on that side), "default" (values, none in the lookup → group C). A wins over B over C over gated.
-- Output: sector × group from dc:type × group from hasType × records, with records whose hasType has an IRI target.
-- Run with --root data/analysis from the gemea root (the lookup path is relative to it).
WITH
lk AS (
    SELECT k AS label, json_extract_string(j, '$."' || k || '".group') AS grp
    FROM (SELECT json AS j FROM read_json_objects('config/transform/audio_type2class.json')),
         unnest(json_keys(j)) AS t(k)
    WHERE k NOT IN ('_doc', 'Muster', 'default')
),
aud AS (
    SELECT obj_id, sector::INTEGER AS sector FROM objects WHERE mediatype = 1
),
v AS (
    SELECT s.obj_id, s.property, trim(s.label) AS label, s.target_uri
    FROM statements s JOIN aud USING (obj_id)
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('dcType', 'hasType') AND s.label IS NOT NULL
),
g AS (
    SELECT v.obj_id, v.property,
           CASE WHEN bool_or(lk.grp = 'A') THEN 'A'
                WHEN bool_or(lk.grp = 'B') THEN 'B'
                WHEN bool_or(lk.grp = 'C') THEN 'C'
                WHEN bool_or(lk.label IS NOT NULL) THEN 'gated'
                ELSE 'default' END AS grp,
           bool_or(v.target_uri IS NOT NULL) AS has_iri
    FROM v LEFT JOIN lk ON lk.label = v.label
    GROUP BY v.obj_id, v.property
)
SELECT a.sector,
       coalesce(d.grp, 'none') AS group_from_dctype,
       coalesce(h.grp, 'none') AS group_from_hastype,
       count(*) AS n_records,
       count(*) FILTER (WHERE h.has_iri) AS n_hastype_iri
FROM aud a
LEFT JOIN g d ON d.obj_id = a.obj_id AND d.property = 'dcType'
LEFT JOIN g h ON h.obj_id = a.obj_id AND h.property = 'hasType'
GROUP BY ALL
ORDER BY a.sector, n_records DESC;
