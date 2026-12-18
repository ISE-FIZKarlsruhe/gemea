-- digitisation_coverage_signals: which signals tell a full digitisation from a single preview image, per sector and
-- source format (objects.source_record_type, the source schema namespace; NULL shown as '(none)'), plus a sector
-- total (source_record_type 'ALL') and an all-sector total (sector 0).
-- Columns: records; with Aggregation isShownBy / isShownAt / hasView; WebResource nodes per record (distinct
-- WebResource node_uri) binned 0, 1, 2-10, >10; ProvidedCHO isPartOf by value kind (literal = collection name;
-- uri_or_node = ext_uri, node_ext, node_int or dangling id, mostly the parent object). Only class ProvidedCHO counts
-- for isPartOf (Agent isPartOf = provider organisation, not object membership).
-- Binaries (the cortex binaries block) are not extracted into the Parquet, so no binaries column.
-- Run with --root data/analysis.
WITH r AS (
    SELECT obj_id, sector::INTEGER AS sector, coalesce(source_record_type, '(none)') AS src FROM objects
),
agg AS (
    SELECT obj_id, bool_or(property = 'isShownBy') AS shown_by, bool_or(property = 'isShownAt') AS shown_at,
           bool_or(property = 'hasView') AS has_view
    FROM statements WHERE class = 'Aggregation' AND property IN ('isShownBy', 'isShownAt', 'hasView') GROUP BY obj_id
),
wr AS (
    SELECT obj_id, count(DISTINCT node_uri) AS n_wr FROM statements WHERE class = 'WebResource' GROUP BY obj_id
),
ipo AS (
    SELECT obj_id, bool_or(value_kind = 'literal') AS ipo_lit, bool_or(value_kind <> 'literal') AS ipo_ref
    FROM statements WHERE class = 'ProvidedCHO' AND property = 'isPartOf' GROUP BY obj_id
),
j AS (
    SELECT r.sector, r.src, r.obj_id, coalesce(a.shown_by, false) AS shown_by, coalesce(a.shown_at, false) AS shown_at,
           coalesce(a.has_view, false) AS has_view, coalesce(w.n_wr, 0) AS n_wr,
           coalesce(i.ipo_lit, false) AS ipo_lit, coalesce(i.ipo_ref, false) AS ipo_ref
    FROM r LEFT JOIN agg a USING (obj_id) LEFT JOIN wr w USING (obj_id) LEFT JOIN ipo i USING (obj_id)
),
g AS (
    SELECT coalesce(sector, 0) AS sector, coalesce(src, 'ALL') AS source_record_type, count(*) AS n_records,
           count_if(shown_by) AS n_isShownBy, count_if(shown_at) AS n_isShownAt, count_if(has_view) AS n_hasView,
           count_if(n_wr = 0) AS n_wr_0, count_if(n_wr = 1) AS n_wr_1,
           count_if(n_wr BETWEEN 2 AND 10) AS n_wr_2_10, count_if(n_wr > 10) AS n_wr_gt10,
           count_if(ipo_lit) AS n_isPartOf_literal, count_if(ipo_ref) AS n_isPartOf_uri_or_node,
           count_if(ipo_lit AND n_wr > 1) AS n_isPartOf_literal_wr_gt1,
           count_if(NOT ipo_lit AND n_wr > 1) AS n_no_isPartOf_literal_wr_gt1
    FROM j GROUP BY GROUPING SETS ((sector, src), (sector), ())
)
SELECT g.sector, coalesce(l.sector_label, 'All sectors') AS sector_label, g.*  EXCLUDE (sector),
       round(100.0 * (n_wr_gt10 + n_wr_2_10) / n_records, 2) AS pct_wr_gt1,
       round(100.0 * n_isPartOf_literal / n_records, 2) AS pct_isPartOf_literal,
       round(100.0 * n_isPartOf_literal_wr_gt1 / nullif(n_isPartOf_literal, 0), 2) AS pct_wr_gt1_given_isPartOf_literal,
       round(100.0 * n_no_isPartOf_literal_wr_gt1 / nullif(n_records - n_isPartOf_literal, 0), 2) AS pct_wr_gt1_given_no_isPartOf_literal
FROM g LEFT JOIN sector_labels l USING (sector)
ORDER BY g.sector, g.source_record_type = 'ALL' DESC, g.n_records DESC;
