-- hastype_manuscript_labels: edm:hasType labels that are or contain Handschrift, Autograph or Manuskript, per label,
-- for mocho cls-D52 decision 3. Run with --root data/analysis.
-- hasType = statements with cortex key 'hasType' on any class (ProvidedCHO, Event; column cls). Label = the statement
-- label, trimmed. match = exact (lower(label) is one of the three words) or contains (word anywhere, case-insensitive,
-- e.g. 'Musikhandschrift', 'Autograph (Musik)'). Records with an htype = hierarchy_type not NULL; top_htype = the most
-- frequent htype (label from htype_labels) among them; media types = mediatype_label with record counts, by frequency;
-- top_iri = most frequent target_uri of the statements with this label.
WITH ht AS (
    SELECT sector, obj_id, class AS cls, trim(label) AS label, target_uri
    FROM statements
    WHERE property = 'hasType' AND regexp_matches(lower(label), 'handschrift|autograph|manuskript')
),
m AS (
    SELECT h.*, o.hierarchy_type, o.mediatype,
           CASE WHEN lower(h.label) IN ('handschrift', 'autograph', 'manuskript') THEN 'exact' ELSE 'contains' END AS match
    FROM ht h JOIN objects o USING (obj_id)
),
rec AS (SELECT DISTINCT label, cls, match, obj_id, sector, hierarchy_type, mediatype FROM m),
base AS (
    SELECT label, cls, any_value(match) AS match, count(*) AS n_records,
           count(*) FILTER (WHERE sector = 1) AS s1_archive, count(*) FILTER (WHERE sector = 2) AS s2_library,
           count(*) FILTER (WHERE sector = 3) AS s3_monument, count(*) FILTER (WHERE sector = 4) AS s4_research,
           count(*) FILTER (WHERE sector = 5) AS s5_media_library, count(*) FILTER (WHERE sector = 6) AS s6_museum,
           count(*) FILTER (WHERE sector = 7) AS s7_other,
           count(*) FILTER (WHERE hierarchy_type IS NOT NULL) AS n_with_htype
    FROM rec GROUP BY label, cls
),
htop AS (
    SELECT label, cls, arg_max(hierarchy_type, n) AS top_htype, max(n) AS top_htype_n
    FROM (SELECT label, cls, hierarchy_type, count(*) AS n FROM rec WHERE hierarchy_type IS NOT NULL GROUP BY ALL)
    GROUP BY label, cls
),
mt AS (
    SELECT label, cls, string_agg(coalesce(l.mediatype_label, 'none') || ' ' || n, '; ' ORDER BY n DESC) AS mediatypes
    FROM (SELECT label, cls, mediatype, count(*) AS n FROM rec GROUP BY ALL) x
    LEFT JOIN mediatype_labels l USING (mediatype)
    GROUP BY label, cls
),
iri AS (
    SELECT label, cls, arg_max(target_uri, n) AS top_iri, max(n) AS top_iri_n, count(*) AS n_iris
    FROM (SELECT label, cls, target_uri, count(*) AS n FROM m WHERE target_uri IS NOT NULL GROUP BY ALL)
    GROUP BY label, cls
)
SELECT b.label, b.match, b.cls, b.n_records, b.s1_archive, b.s2_library, b.s3_monument, b.s4_research,
       b.s5_media_library, b.s6_museum, b.s7_other, b.n_with_htype,
       h.top_htype, (SELECT htype_label FROM htype_labels hl WHERE hl.hierarchy_type = h.top_htype) AS top_htype_label,
       h.top_htype_n, t.mediatypes, i.top_iri, i.top_iri_n, i.n_iris
FROM base b
LEFT JOIN htop h USING (label, cls)
LEFT JOIN mt t USING (label, cls)
LEFT JOIN iri i USING (label, cls)
ORDER BY b.match DESC, b.n_records DESC;
