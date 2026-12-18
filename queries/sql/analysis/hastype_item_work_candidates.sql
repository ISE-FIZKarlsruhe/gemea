-- zettel, illustration, flugblatt -- these are all Item and Work. What else am I missing?"; label list from the survey
-- hastype_image_top_labels_20261208.csv). One row per candidate label: group, proposed rule, records with that exact
-- ProvidedCHO hasType label (trimmed) outside audio and video, records that also have an htype (htype wins in sectors 1
-- and 2), records per sector, records per media type, the most frequent external IRI and the number of distinct IRIs.
-- rule: item_work = mocho:Item on the record + a mocho:Work node; item_only = mocho:Item, no Work (not a creation);
-- open = needs a sample check (printed editions or parts of books). Run with --root data/analysis.
WITH
cand(label, grp, rule) AS (VALUES
    ('Fotografie', 'photograph', 'item_work'), ('Foto', 'photograph', 'item_work'),
    ('Bild / Foto', 'photograph', 'item_work'), ('Schwarzweißfotografie', 'photograph', 'item_work'),
    ('Dokumentarfotografie', 'photograph', 'item_work'), ('Dokumentarfotografie (Visuelles Werk)', 'photograph', 'item_work'),
    ('Standfotografie', 'photograph', 'item_work'), ('Standfoto', 'photograph', 'item_work'),
    ('Stereofoto', 'photograph', 'item_work'), ('Vintage Print', 'photograph', 'item_work'),
    ('Kontaktbogen', 'photograph', 'item_work'), ('Positiv', 'photograph', 'item_work'),
    ('Schwarzweiß-Positiv', 'photograph', 'item_work'), ('Negativ', 'photograph', 'item_work'),
    ('Negativ s/w', 'photograph', 'item_work'), ('Mittelformatnegativ', 'photograph', 'item_work'),
    ('Dia', 'photograph', 'item_work'), ('Diapositiv', 'photograph', 'item_work'),
    ('Glasdiapositiv', 'photograph', 'item_work'), ('Diapositiv/Farbe', 'photograph', 'item_work'),
    ('Schrägluftaufnahme', 'photograph', 'item_work'),
    ('Postkarte', 'card', 'item_work'), ('Ansichtskarte / Motivkarte', 'card', 'item_work'),
    ('Zettel', 'zettel', 'item_work'), ('Theaterzettel', 'zettel', 'item_work'), ('Programmzettel', 'zettel', 'item_work'),
    ('Flugblatt', 'flugblatt', 'item_work'), ('Flugschrift', 'flugblatt', 'item_work'),
    ('Plakat', 'poster', 'item_work'),
    ('Zeichnung', 'drawing', 'item_work'), ('Handzeichnung', 'drawing', 'item_work'),
    ('Zeichnung / Skizze', 'drawing', 'item_work'), ('Skizze', 'drawing', 'item_work'),
    ('Zeichnung/Druckgrafik', 'drawing', 'item_work'), ('Plan', 'drawing', 'item_work'),
    ('Lichtpause', 'drawing', 'item_work'), ('Schemazeichnung', 'drawing', 'item_work'),
    ('Druckgraphik', 'print', 'item_work'), ('Druckgrafik', 'print', 'item_work'),
    ('Druck', 'print', 'item_work'), ('Grafik', 'print', 'item_work'),
    ('Gemälde', 'painting', 'item_work'), ('Miniatur', 'painting', 'item_work'),
    ('Collage', 'painting', 'item_work'), ('Farbige Arbeit auf Papier', 'painting', 'item_work'),
    ('Aquarell', 'painting', 'item_work'),
    ('Urkunde', 'charter_letter', 'item_work'), ('Urkunden', 'charter_letter', 'item_work'),
    ('Brief', 'charter_letter', 'item_work'),
    ('Fahrschein', 'ephemera', 'item_work'),
    ('Trockenpräparat', 'specimen', 'item_only'),
    ('Illustration', 'illustration', 'open'),
    ('Karte', 'map', 'open'), ('Landkarte', 'map', 'open'), ('Topographische Karte', 'map', 'open'),
    ('Karte / Plan', 'map', 'open')
),
o AS (
    SELECT obj_id, sector::INTEGER AS sector, mediatype, hierarchy_type FROM objects
    WHERE mediatype IS NULL OR mediatype NOT IN (1, 5)
),
ht AS (
    SELECT DISTINCT s.obj_id, trim(s.label) AS label,
           CASE WHEN s.value_kind = 'node_ext' THEN s.target_uri END AS iri
    FROM statements s
    WHERE s.class = 'ProvidedCHO' AND s.property = 'hasType' AND s.label IS NOT NULL
),
hit AS (
    SELECT c.label, c.grp, c.rule, o.obj_id, o.sector, o.mediatype, o.hierarchy_type, ht.iri
    FROM cand c JOIN ht ON ht.label = c.label JOIN o USING (obj_id)
),
per_sector AS (
    SELECT label, string_agg(sector || ':' || n, ' ' ORDER BY sector) AS by_sector
    FROM (SELECT label, sector, count(DISTINCT obj_id) AS n FROM hit GROUP BY ALL) GROUP BY label
),
per_mt AS (
    SELECT label, string_agg(coalesce(mediatype::VARCHAR, 'null') || ':' || n, ' ' ORDER BY mediatype) AS by_mediatype
    FROM (SELECT label, mediatype, count(DISTINCT obj_id) AS n FROM hit GROUP BY ALL) GROUP BY label
),
top_iri AS (
    SELECT label, iri AS top_iri, n_iri_records FROM (
        SELECT label, iri, count(DISTINCT obj_id) AS n_iri_records,
               row_number() OVER (PARTITION BY label ORDER BY count(DISTINCT obj_id) DESC, iri) AS rn
        FROM hit WHERE iri IS NOT NULL GROUP BY label, iri
    ) WHERE rn = 1
)
SELECT c.grp AS "group", c.label, c.rule,
       count(DISTINCT h.obj_id) AS n_records,
       count(DISTINCT h.obj_id) FILTER (WHERE h.hierarchy_type IS NOT NULL) AS n_with_htype,
       any_value(ps.by_sector) AS by_sector,
       any_value(pm.by_mediatype) AS by_mediatype,
       any_value(t.top_iri) AS top_iri,
       count(DISTINCT h.iri) AS n_distinct_iris
FROM cand c
LEFT JOIN hit h USING (label)
LEFT JOIN per_sector ps USING (label)
LEFT JOIN per_mt pm USING (label)
LEFT JOIN top_iri t USING (label)
GROUP BY c.grp, c.label, c.rule
ORDER BY c.grp, n_records DESC;
