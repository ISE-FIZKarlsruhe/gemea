-- Faust frames. One row per record: sector, media type (code + label),
-- ProvidedCHO hierarchyType (code + label), every dcType value and every hasType value ("label <IRI>", ' | ' separated),
-- edm:type, and the composer signal of tgdk-D16 (a creator or contributor name with the role "(Komponist...)").
-- in_layer = false: the record is not in the --root layer. Run with --root data/analysis and with
-- --root data/analysis_goethe_faust (the 2026-02 API download); a record missing from one may be in the other.
-- Label caveat as in faust_examples_type_signals: statements.label is the entry's own text or the Concept prefLabel.
WITH
ex(code, obj_id) AS (VALUES
    ('EG01', '5ODCM46WL6NHP2ZVX2ELIOJW6R52P554'), ('EG07', 'P5QFMJZ33ZZ2NSSRBAH2LJOCHXRN6PCW'),
    ('EG08', 'LVCDZQ3VOVJ5DOVCUFMEFJYAMVUKHK6M'), ('EG09', '4VTG3ZUJA47JC4BPK6BFIV24FCBI27H6'),
    ('EG10', 'PBTQSCHNMVI5TV25H4AEWCXCTBEMIFXP'), ('EG11', 'YUHB35CBB6X6EQECCN2MY2P3SG5XRSBK'),
    ('EG12', 'KV77BQLXSZIHTQQ7XI7HBYF3TCAX2GXF'), ('EG13', 'LKW7S263XHIIB3DKALX73G6S6VBIR4UH'),
    ('EG20', 'GJAFP4CEYCQ6MSM54ENC67MHRC44JRLW'), ('EG22', '7NBEMRVLI5TBCFODES5X22QRYHRTO6AI')
),
st AS (
    SELECT s.obj_id, s.class, s.node_uri, s.property, s.value_kind, s.target_uri, s.label
    FROM statements s SEMI JOIN ex USING (obj_id)
),
agent_names AS (
    SELECT obj_id, node_uri, min(label) AS label FROM st WHERE class = 'Agent' AND property = 'prefLabel' GROUP BY ALL
),
cho AS (
    SELECT obj_id,
           string_agg(DISTINCT label, ' | ') FILTER (WHERE property = 'hierarchyType') AS htype_code,
           string_agg(DISTINCT coalesce(label, '') || CASE WHEN target_uri LIKE 'http%' THEN ' <' || target_uri || '>' ELSE '' END, ' | ')
               FILTER (WHERE property = 'dcType') AS dc_type,
           string_agg(DISTINCT coalesce(label, '') || CASE WHEN target_uri LIKE 'http%' THEN ' <' || target_uri || '>' ELSE '' END, ' | ')
               FILTER (WHERE property = 'hasType') AS has_type,
           string_agg(DISTINCT label, ' | ') FILTER (WHERE property = 'edmType') AS edm_type
    FROM st WHERE class = 'ProvidedCHO' GROUP BY obj_id
),
composer AS (
    SELECT s.obj_id, string_agg(DISTINCT s.property || ': ' || coalesce(s.label, a.label), ' | ') AS composer_agents
    FROM st s LEFT JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')
      AND coalesce(s.label, a.label) ILIKE '%(komponist%'
    GROUP BY s.obj_id
)
SELECT e.code, e.obj_id, o.obj_id IS NOT NULL AS in_layer,
       o.sector, sl.sector_label,
       o.mediatype, ml.mediatype_label,
       coalesce(c.htype_code, o.hierarchy_type) AS htype_code, hl.htype_label,
       c.dc_type, c.has_type, coalesce(c.edm_type, o.edm_type) AS edm_type,
       cp.composer_agents IS NOT NULL AS composer_role, cp.composer_agents
FROM ex e
LEFT JOIN objects o USING (obj_id)
LEFT JOIN cho c USING (obj_id)
LEFT JOIN composer cp USING (obj_id)
LEFT JOIN sector_labels sl ON CAST(sl.sector AS BIGINT) = o.sector
LEFT JOIN mediatype_labels ml ON CAST(ml.mediatype AS INTEGER) = CAST(o.mediatype AS INTEGER)
LEFT JOIN htype_labels hl ON hl.hierarchy_type = coalesce(c.htype_code, o.hierarchy_type)
ORDER BY e.code;
