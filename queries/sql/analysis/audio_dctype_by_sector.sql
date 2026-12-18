-- audio_dctype_by_sector: audio records (objects.mediatype 1 = mt001 Audio) per sector × dc:type × edm:hasType, for
-- the mocho audio typing decision.
-- dc_type / has_type: the ProvidedCHO dcType / hasType labels of the record, each sorted and joined with ' | '
-- when a record has several (NULL when absent). One row per sector × dc_type × has_type; sectors without any
-- audio record get one row with n_records 0 (sector 3 Monument Preservation). example_obj_id: smallest obj_id.
-- Run with --root data/analysis.
WITH
audio AS (
    SELECT sector::INTEGER AS sector, obj_id FROM objects WHERE mediatype = 1
),
types AS (
    SELECT s.obj_id,
           string_agg(DISTINCT s.label, ' | ' ORDER BY s.label) FILTER (WHERE s.property = 'dcType') AS dc_type,
           string_agg(DISTINCT s.label, ' | ' ORDER BY s.label) FILTER (WHERE s.property = 'hasType') AS has_type
    FROM statements s SEMI JOIN audio a ON a.obj_id = s.obj_id
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('dcType', 'hasType')
    GROUP BY s.obj_id
),
counts AS (
    SELECT a.sector, t.dc_type, t.has_type, count(*) AS n_records, min(a.obj_id) AS example_obj_id
    FROM audio a LEFT JOIN types t USING (obj_id)
    GROUP BY ALL
),
sectors AS (
    SELECT DISTINCT sector::INTEGER AS sector FROM objects
)
SELECT s.sector, l.sector_label, c.dc_type, c.has_type, coalesce(c.n_records, 0) AS n_records, c.example_obj_id
FROM sectors s
LEFT JOIN counts c USING (sector)
LEFT JOIN sector_labels l USING (sector)
ORDER BY s.sector, n_records DESC, c.dc_type, c.has_type
