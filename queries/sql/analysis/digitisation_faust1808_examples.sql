-- digitisation_faust1808_examples: digitisation signals of three Faust 1808 records (two BSB MARC, one SBB METS/MODS):
-- WebResource nodes, isShownBy / isShownAt / hasView values, ProvidedCHO isPartOf values. Binaries are not in the
-- Parquet. Companion of digitisation_coverage_signals. Run with --root data/analysis.
WITH ids AS (
    SELECT unnest(['5ODCM46WL6NHP2ZVX2ELIOJW6R52P554', 'J3UMIRQHBYCC62DRPSA5AQOVU7535MIE',
                   'DBIXBKOJNNKJDYAQBE3X7BRI6L4JYCHK']) AS obj_id
),
s AS (SELECT st.* FROM statements st JOIN ids USING (obj_id))
SELECT o.obj_id, o.sector, o.source_record_type, o.provider_id,
       (SELECT count(DISTINCT node_uri) FROM s WHERE s.obj_id = o.obj_id AND class = 'WebResource') AS n_webresources,
       (SELECT count(*) FROM s WHERE s.obj_id = o.obj_id AND class = 'Aggregation' AND property = 'hasView') AS n_hasView,
       (SELECT string_agg(DISTINCT target_uri, ' | ') FROM s WHERE s.obj_id = o.obj_id AND class = 'Aggregation' AND property = 'isShownBy') AS isShownBy,
       (SELECT string_agg(DISTINCT target_uri, ' | ') FROM s WHERE s.obj_id = o.obj_id AND class = 'Aggregation' AND property = 'isShownAt') AS isShownAt,
       (SELECT string_agg(DISTINCT coalesce(label, target_uri), ' | ') FROM s WHERE s.obj_id = o.obj_id AND class = 'ProvidedCHO' AND property = 'isPartOf') AS isPartOf
FROM objects o JOIN ids USING (obj_id)
ORDER BY o.obj_id;
