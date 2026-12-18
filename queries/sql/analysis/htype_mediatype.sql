-- htype_mediatype: records per sector × hierarchy type × media type, with media type labels. Answers whether
-- a sector's records are digitised (mt007 = no digital representation) per hierarchy type, e.g. whether the
-- archive dump holds non-digitised Bestand or Tektonik records.
SELECT o.sector, o.hierarchy_type, o.mediatype, m.mediatype_label,
       count(*) AS n_records
FROM objects o
LEFT JOIN mediatype_labels m USING (mediatype)
GROUP BY ALL
ORDER BY o.sector, o.hierarchy_type, n_records DESC
