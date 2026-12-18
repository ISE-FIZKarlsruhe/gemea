-- Does any record carry more than one media type (vocnet medientyp IRI)?
-- Where does the media type sit in the cortex record: on edm.RDF.WebResource.type
-- and/or as an edm.RDF.Concept declaration, and do the two agree?
-- For the skos:definition of mocho:mediaType.
-- Per record: the lowest and highest code on WebResource.type and on Concept.about
-- (a record is mixed iff lowest <> highest). One row per sector x those four codes,
-- with records and one example record.
WITH wr AS (
    SELECT obj_id,
           min(target_uri) AS wr_min,
           max(target_uri) AS wr_max
    FROM statements
    WHERE class = 'WebResource' AND property = 'type'
      AND target_uri LIKE 'http://ddb.vocnet.org/medientyp/%'
    GROUP BY obj_id
),
cn AS (
    SELECT obj_id,
           min(node_uri) AS cn_min,
           max(node_uri) AS cn_max
    FROM statements
    WHERE class = 'Concept' AND node_uri LIKE 'http://ddb.vocnet.org/medientyp/%'
    GROUP BY obj_id
)
SELECT o.sector,
       replace(wr.wr_min, 'http://ddb.vocnet.org/medientyp/', '') AS webresource_min,
       replace(wr.wr_max, 'http://ddb.vocnet.org/medientyp/', '') AS webresource_max,
       replace(cn.cn_min, 'http://ddb.vocnet.org/medientyp/', '') AS concept_min,
       replace(cn.cn_max, 'http://ddb.vocnet.org/medientyp/', '') AS concept_max,
       (wr.wr_min <> wr.wr_max OR cn.cn_min <> cn.cn_max)         AS mixed,
       (wr.wr_min = cn.cn_min AND wr.wr_max = cn.cn_max)          AS webresource_equals_concept,
       count(*)                                                    AS records,
       min(o.obj_id)                                               AS example_obj_id
FROM objects o
LEFT JOIN wr USING (obj_id)
LEFT JOIN cn USING (obj_id)
GROUP BY ALL
ORDER BY o.sector, records DESC
