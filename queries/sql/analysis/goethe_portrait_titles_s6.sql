-- goethe_portrait_titles_s6: museum records (sector 6) titled "<maker>: Johann Wolfgang von Goethe", the portraits
-- that the v1 index showed with Goethe as creator and v2.0 graph/ddbedm no longer does
--. Per record: the title and every ProvidedCHO property that points to Goethe's
-- GND IRI (118540238, any scheme), or "none". Whitespace in titles is collapsed (the Bovy title has a line break), so the source encoding can be compared with both graphs.
-- Run: .venv/bin/python scripts/analysis/run_queries.py --only goethe_portrait_titles_s6
WITH titled AS (
    SELECT DISTINCT obj_id, regexp_replace(trim(label), '\s+', ' ', 'g') AS title
    FROM statements
    WHERE sector = 6 AND class = 'ProvidedCHO' AND property = 'title'
      AND regexp_matches(regexp_replace(trim(label), '\s+', ' ', 'g'), '^[^:]+: ?Johann Wolfgang von Goethe$')
), goethe AS (
    SELECT obj_id, string_agg(DISTINCT property || '/' || value_kind, '; ' ORDER BY property || '/' || value_kind) AS goethe_links
    FROM statements
    WHERE sector = 6 AND class = 'ProvidedCHO' AND target_uri LIKE '%d-nb.info/gnd/118540238'
    GROUP BY obj_id
)
SELECT t.obj_id, t.title, coalesce(g.goethe_links, 'none') AS goethe_links, o.provider_id, o.dataset_label
FROM titled t
LEFT JOIN goethe g USING (obj_id)
LEFT JOIN objects o USING (obj_id)
ORDER BY t.title LIKE 'Bovy%' DESC, goethe_links, t.title;
