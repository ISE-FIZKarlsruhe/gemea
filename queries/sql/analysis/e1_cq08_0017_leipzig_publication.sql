-- e1_cq08_0017_leipzig_publication: per-record check of CQ08-0017 ("books published by publishers in Leipzig") on
-- graph/ddbedm, which returned 2,223,263 TEXT records with a publication event placed in Leipzig.
-- Event nodes are shared across records in the KG, so a shared node may carry places of other records.
-- The Parquet keeps each record's own events: count TEXT records whose own publication event (LIDO
-- eventType/publication or lido00228) has a place labelled Leipzig, per sector.
WITH ev AS (
    SELECT sector, obj_id, node_uri
    FROM statements
    WHERE class = 'Event' AND property = 'hasType'
      AND target_uri IN ('http://terminology.lido-schema.org/eventType/publication',
                         'http://terminology.lido-schema.org/lido00228')
),
lz AS (
    SELECT DISTINCT sector, obj_id, node_uri
    FROM statements
    WHERE class = 'Event' AND property = 'happenedAt' AND label ILIKE 'Leipzig'
)
SELECT o.sector, count(DISTINCT o.obj_id) AS text_records
FROM ev JOIN lz USING (sector, obj_id, node_uri)
JOIN objects o ON o.sector = ev.sector AND o.obj_id = ev.obj_id
WHERE o.edm_type = 'TEXT'
GROUP BY o.sector
ORDER BY o.sector;
