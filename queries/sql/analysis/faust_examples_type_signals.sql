-- 2026-12-02), as input for a figure of how a record is typed (sector -> media type -> dc:type / edm:hasType).
-- One row per record x signal value: sector (with label), media type (code + label), hierarchy type, edm:type, and each
-- ProvidedCHO dcType / hasType value: value kind, resource URI and label.
-- Caveat: statements.label holds the entry's own "$" text, or the Concept's prefLabel when "$" is empty; the Parquet
-- cannot tell which. The transform (scripts/transform/emitters.py, retype_entities, audio dispatch) matches the dcType
-- "$" text against config/transform/audio_type2class.json, not the URI and not hasType; check "$" in the cortex JSON
-- (scripts/utils/fetch_ddb_json.py) before relying on the label.
-- Run with --root data/analysis_goethe_faust (or data/analysis).
WITH
ex(example, obj_id) AS (VALUES
    ('ex01', 'NEL6FUWBOR4IGNBIWEITW63XM7TWO46L'), ('ex02', 'P5QFMJZ33ZZ2NSSRBAH2LJOCHXRN6PCW'),
    ('ex03', 'GJAFP4CEYCQ6MSM54ENC67MHRC44JRLW'), ('ex04', 'KV77BQLXSZIHTQQ7XI7HBYF3TCAX2GXF'),
    ('ex05', 'P7ETLZKG7UFBRFPMJY3ILURO4TDGMPCO'), ('ex06', 'YUHB35CBB6X6EQECCN2MY2P3SG5XRSBK'),
    ('ex07', '7NBEMRVLI5TBCFODES5X22QRYHRTO6AI')
),
rec AS (
    SELECT e.example, o.obj_id, o.sector::INTEGER AS sector, o.mediatype, o.hierarchy_type
    FROM ex e JOIN objects o USING (obj_id)
),
titles AS (
    SELECT s.obj_id, min(s.label) AS title FROM statements s SEMI JOIN ex USING (obj_id)
    WHERE s.class = 'ProvidedCHO' AND s.property = 'title' GROUP BY s.obj_id
),
edm_type AS (
    SELECT s.obj_id, string_agg(DISTINCT s.label, ', ') AS edm_type FROM statements s SEMI JOIN ex USING (obj_id)
    WHERE s.class = 'ProvidedCHO' AND s.property = 'edmType' GROUP BY s.obj_id
),
signals AS (
    SELECT s.obj_id, s.property, s.value_kind, s.target_uri, s.label, s.lang FROM statements s SEMI JOIN ex USING (obj_id)
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('dcType', 'hasType')
)
SELECT r.example, r.obj_id, t.title, r.sector, sl.sector_label, r.mediatype, ml.* EXCLUDE (mediatype),
       r.hierarchy_type, et.edm_type, sg.property AS signal_property, sg.value_kind, sg.target_uri AS signal_uri,
       sg.label AS signal_label, sg.lang AS signal_lang
FROM rec r
LEFT JOIN titles t USING (obj_id)
LEFT JOIN edm_type et USING (obj_id)
LEFT JOIN sector_labels sl ON sl.sector = r.sector
LEFT JOIN mediatype_labels ml ON ml.mediatype = r.mediatype
LEFT JOIN signals sg USING (obj_id)
ORDER BY r.example, sg.property, sg.label
