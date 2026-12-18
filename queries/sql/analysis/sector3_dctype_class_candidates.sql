-- Candidate rows for the sector 3 dc:type → class lookup (cls-D22 second amendment,
-- Classes: built and site types → mocho:ImmovableHeritage; coins → mocho:MovableHeritage;
-- photographs → mocho:ImageWork; anything else → mocho:TangibleHeritage (fallback).
-- The keyword rules are a first pass only; the `rule` column says which rule fired.
WITH v AS (
    SELECT trim(label) AS dc_type, count(DISTINCT obj_id) AS records, min(obj_id) AS example_obj_id
    FROM statements
    WHERE sector = 3 AND class = 'ProvidedCHO' AND property = 'dcType' AND trim(label) <> ''
    GROUP BY 1
),
k AS (
    SELECT *, lower(dc_type) AS l FROM v
)
SELECT
    dc_type,
    records,
    CASE
        WHEN regexp_matches(l, 'münze|muenze|taler|pfennig|groschen|denar|heller|gulden|dukat|brakteat')
            THEN 'mocho:MovableHeritage'
        WHEN regexp_matches(l, '^(diapositiv|negativ|fotografie|foto|photographie|luftbild|glasplattennegativ)$')
            THEN 'mocho:ImageWork'
        WHEN regexp_matches(l, 'haus|denkmal|kirche|kapelle|burg|schloss|schloß|turm|mühle|muehle|brücke|bruecke|park|garten|anlage|hof\b|gehöft|scheune|stall|villa|tor\b|mauer|friedhof|grab|kloster|rathaus|bahnhof|fabrik|siedlung|platz|straße|strasse|wall|befestigung|wehr|bau\b|gebäude|gebaeude|halle|schule|pfarr|kreuz|brunnen|bunker|ruine|landgut|gut\b|wohn|speicher|ensemble|gesamtanlage')
            THEN 'mocho:ImmovableHeritage'
        ELSE 'mocho:TangibleHeritage'
    END AS suggested_class,
    CASE
        WHEN regexp_matches(l, 'münze|muenze|taler|pfennig|groschen|denar|heller|gulden|dukat|brakteat') THEN 'coin keyword'
        WHEN regexp_matches(l, '^(diapositiv|negativ|fotografie|foto|photographie|luftbild|glasplattennegativ)$') THEN 'photograph keyword'
        WHEN regexp_matches(l, 'haus|denkmal|kirche|kapelle|burg|schloss|schloß|turm|mühle|muehle|brücke|bruecke|park|garten|anlage|hof\b|gehöft|scheune|stall|villa|tor\b|mauer|friedhof|grab|kloster|rathaus|bahnhof|fabrik|siedlung|platz|straße|strasse|wall|befestigung|wehr|bau\b|gebäude|gebaeude|halle|schule|pfarr|kreuz|brunnen|bunker|ruine|landgut|gut\b|wohn|speicher|ensemble|gesamtanlage') THEN 'built/site keyword'
        ELSE 'no keyword (fallback)'
    END AS rule,
    example_obj_id
FROM k
ORDER BY records DESC, dc_type;
