-- s4_s7_records_by_mediatype: records of sectors 4 (Research) and 7 (Other) per media type, for mocho
-- cls-D12 (no sector standard for sectors 4 and 7; they follow the dispatch per sector and media type), 2026-11-30.
SELECT o.sector, l.sector_label, o.mediatype, m.mediatype_label, count(*) AS n_records
FROM objects o
LEFT JOIN sector_labels l ON l.sector = o.sector
LEFT JOIN mediatype_labels m ON m.mediatype = o.mediatype
WHERE o.sector IN (4, 7)
GROUP BY ALL
ORDER BY o.sector, n_records DESC;
