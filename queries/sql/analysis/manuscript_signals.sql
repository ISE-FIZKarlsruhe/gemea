-- manuscript_signals: records that signal a manuscript, per sector and signal
-- Signals: hierarchy type htype_013 "Manuscript" (Handschrift); a ProvidedCHO dc:type containing "Handschrift".
-- A record can carry both signals, so the rows do not add up to a record total.
-- Run from the gemea folder.
WITH htype AS (
    SELECT sector, 'htype_013 Manuscript' AS signal, true AS has_htype, count(*) AS n_records
    FROM objects
    WHERE hierarchy_type = 'htype_013'
    GROUP BY ALL
),
dctype AS (
    SELECT o.sector, 'dc:type contains Handschrift' AS signal, o.hierarchy_type IS NOT NULL AS has_htype,
           count(DISTINCT s.obj_id) AS n_records
    FROM statements s JOIN objects o USING (obj_id)
    WHERE s.class = 'ProvidedCHO' AND s.property = 'dcType' AND s.label ILIKE '%handschrift%'
    GROUP BY ALL
)
SELECT * FROM htype
UNION ALL
SELECT * FROM dctype
ORDER BY signal, sector, has_htype;
