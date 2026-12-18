-- wemi_signals_s2: share of Library (sector 2) records that carry Manifestation signals vs Item (copy) signals,
-- per signal and as the four combinations; for all of sector 2 (hierarchy_type 'ALL') and per hierarchy type.
-- Backs the claim that a library record sits at Manifestation level with an Item attached (Europeana D5.1 v2
-- Table 1, pp. 31-33). Asked by "[SLIDES] after Dryrun". Run with --root data/analysis.
-- Signals (record-level booleans; EDM = statements, portal = record_fields block 'view'):
--   M publisher : ProvidedCHO dcPublisher, or a publication event (LIDO eventType/publication or lido00228
--                 Publishing) with a P11_had_participant. Participant role is not checked, so this is an upper
--                 bound for "publisher" (the agent may be a printer or author).
--   M isbn      : identifier tagged "(isbn)" or portal field flex_bibl_013c "ISBN".
--   M manif_id  : identifier tagged isbn, issn, vd16, vd17 or vd18 (edition-level numbers), or portal ISBN/ISSN/VD16/17/18.
--   M edition   : portal field flex_bibl_005 "Ausgabe" (no EDM key holds an edition statement).
--   M pub_date  : ProvidedCHO issued, or a publication event with occuredAt.
--   I shelfmark : identifier literal "ISIL -- shelfmark" (e.g. "DE-12 -- 4 Eph.pol. 53-1770") or tagged
--                 "(signatur)" / "(inventarnummer)", or portal flex_bibl_014 "Standort" containing " -- ", or
--                 portal flex_mus_neu_410 "Inventarnummer".
--   I provenance: ProvidedCHO key provenance (dcterms:provenance); provenance_proxy = LIDO lido00227 Provenance
--                 event or portal flex_arch_006 "Provenienz" (reported, not used in the combinations).
--   I medium    : ProvidedCHO key medium (dcterms:medium).
--   I digital   : Aggregation isShownBy.
-- Combinations: M = any M signal; I = shelfmark or digital (provenance and medium count too, but are absent);
-- I_copy = shelfmark only (the physical copy, without the digital surrogate).
WITH recs AS (
    SELECT obj_id, coalesce(hierarchy_type, '(none)') AS hierarchy_type FROM objects WHERE sector = 2
),
cho AS (
    SELECT obj_id,
           bool_or(property = 'dcPublisher') AS publisher_key,
           bool_or(property = 'issued') AS issued,
           bool_or(property = 'identifier' AND lower(label) LIKE '%(isbn)%') AS id_isbn,
           bool_or(property = 'identifier'
                   AND regexp_matches(lower(label), '\((isbn|issn|vd16|vd17|vd18)\)\s*$')) AS id_manif,
           bool_or(property = 'identifier' AND value_kind = 'literal'
                   AND (label LIKE '% -- %' OR regexp_matches(lower(label), '\((signatur|inventarnummer)\)\s*$'))) AS id_shelf,
           bool_or(property = 'provenance') AS provenance_key,
           bool_or(property = 'medium') AS medium_key
    FROM statements WHERE sector = 2 AND class = 'ProvidedCHO' GROUP BY obj_id
),
pub_event AS (
    SELECT obj_id, node_uri FROM statements
    WHERE sector = 2 AND class = 'Event' AND property = 'hasType'
      AND target_uri IN ('http://terminology.lido-schema.org/eventType/publication',
                         'http://terminology.lido-schema.org/lido00228')
),
prov_event AS (
    SELECT DISTINCT obj_id FROM statements
    WHERE sector = 2 AND class = 'Event' AND property = 'hasType'
      AND target_uri = 'http://terminology.lido-schema.org/lido00227'
),
ev AS (
    SELECT s.obj_id,
           bool_or(s.property = 'P11_had_participant') AS pub_agent,
           bool_or(s.property IN ('occuredAt', 'occurredAt')) AS pub_time
    FROM statements s JOIN pub_event p USING (obj_id, node_uri)
    WHERE s.sector = 2 AND s.class = 'Event' GROUP BY s.obj_id
),
agg AS (
    SELECT DISTINCT obj_id FROM statements WHERE sector = 2 AND class = 'Aggregation' AND property = 'isShownBy'
),
portal AS (
    SELECT obj_id,
           bool_or(field_key = 'flex_bibl_013c') AS p_isbn,
           bool_or(field_key IN ('flex_bibl_013c', 'flex_bibl_013d', 'flex_bibl_013g', 'flex_bibl_013h', 'flex_bibl_013j')) AS p_manif,
           bool_or(field_key = 'flex_bibl_005') AS p_edition,
           bool_or((field_key = 'flex_bibl_014' AND value LIKE '% -- %') OR field_key = 'flex_mus_neu_410') AS p_shelf,
           bool_or(field_key = 'flex_arch_006') AS p_provenance
    FROM record_fields
    WHERE sector = 2 AND block = 'view'
      AND field_key IN ('flex_bibl_013c', 'flex_bibl_013d', 'flex_bibl_013g', 'flex_bibl_013h', 'flex_bibl_013j',
                        'flex_bibl_005', 'flex_bibl_014', 'flex_mus_neu_410', 'flex_arch_006')
    GROUP BY obj_id
),
flags AS (
    SELECT r.obj_id, r.hierarchy_type,
           coalesce(c.publisher_key, false) OR coalesce(e.pub_agent, false) AS m_publisher,
           coalesce(c.id_isbn, false) OR coalesce(p.p_isbn, false) AS m_isbn,
           coalesce(c.id_manif, false) OR coalesce(p.p_manif, false) AS m_manif_id,
           coalesce(p.p_edition, false) AS m_edition,
           coalesce(c.issued, false) OR coalesce(e.pub_time, false) AS m_pub_date,
           coalesce(c.id_shelf, false) OR coalesce(p.p_shelf, false) AS i_shelfmark,
           coalesce(c.provenance_key, false) AS i_provenance,
           pe.obj_id IS NOT NULL OR coalesce(p.p_provenance, false) AS i_provenance_proxy,
           coalesce(c.medium_key, false) AS i_medium,
           a.obj_id IS NOT NULL AS i_digital
    FROM recs r
    LEFT JOIN cho c USING (obj_id) LEFT JOIN ev e USING (obj_id) LEFT JOIN portal p USING (obj_id)
    LEFT JOIN agg a USING (obj_id) LEFT JOIN prov_event pe USING (obj_id)
),
combo AS (
    SELECT *,
           m_publisher OR m_manif_id OR m_edition OR m_pub_date AS m_any,
           i_shelfmark OR i_digital OR i_provenance OR i_medium AS i_any,
           i_shelfmark OR i_provenance OR i_medium AS i_copy
    FROM flags
),
wide AS (
    SELECT coalesce(hierarchy_type, 'ALL') AS hierarchy_type, count(*) AS n_records,
           count_if(m_publisher) AS m_publisher, count_if(m_isbn) AS m_isbn, count_if(m_manif_id) AS m_manif_id,
           count_if(m_edition) AS m_edition, count_if(m_pub_date) AS m_pub_date,
           count_if(i_shelfmark) AS i_shelfmark, count_if(i_provenance) AS i_provenance,
           count_if(i_provenance_proxy) AS i_provenance_proxy, count_if(i_medium) AS i_medium,
           count_if(i_digital) AS i_digital, count_if(m_any) AS m_any, count_if(i_any) AS i_any, count_if(i_copy) AS i_copy,
           count_if(m_any AND NOT i_any) AS combo_m_only, count_if(i_any AND NOT m_any) AS combo_i_only,
           count_if(m_any AND i_any) AS combo_both, count_if(NOT m_any AND NOT i_any) AS combo_neither,
           count_if(m_any AND NOT i_copy) AS copy_m_only, count_if(i_copy AND NOT m_any) AS copy_i_only,
           count_if(m_any AND i_copy) AS copy_both, count_if(NOT m_any AND NOT i_copy) AS copy_neither
    FROM combo GROUP BY GROUPING SETS ((), (hierarchy_type))
),
long AS (
    UNPIVOT wide ON COLUMNS(* EXCLUDE (hierarchy_type, n_records)) INTO NAME signal VALUE n_with
)
SELECT l.hierarchy_type, h.htype_label, l.n_records, l.signal,
       CASE WHEN signal LIKE 'm\_%' ESCAPE '\' THEN 'Manifestation' WHEN signal LIKE 'i\_%' ESCAPE '\' THEN 'Item'
            WHEN signal LIKE 'combo\_%' ESCAPE '\' THEN 'M x I (shelfmark or digital)'
            ELSE 'M x I_copy (shelfmark only)' END AS level,
       l.n_with, round(100.0 * l.n_with / l.n_records, 2) AS pct
FROM long l LEFT JOIN htype_labels h USING (hierarchy_type)
ORDER BY l.hierarchy_type <> 'ALL', l.n_records DESC, l.hierarchy_type, l.signal;
