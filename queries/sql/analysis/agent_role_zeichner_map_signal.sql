-- agent_role_zeichner_map_signal: records with the role string "Zeichner", per sector x media type x hierarchy
-- type x dc:type, with a map signal per record, to find what marks "Zeichner on a map" for
-- rdaw:P10052 "has cartographer agent of work" (every other Zeichner goes to the generic hub).
-- Role string = one parenthesised part of an agent name, equal to the string,
-- on both paths: ProvidedCHO creator / contributor (name from the Agent prefLabel where the value links one) and
-- hasMet -> Event -> P11_had_participant. One row per combination; each record counts once (its dc:type values
-- are joined into one string, "(none)" without), so n_records adds up to the records with the string.
-- For the agent-role dispatch (2026-11-30).
-- map_signal, first that applies: htype_019 (hierarchy type "Map" / Karte); dctype_map_word (a word of dc:type is a
-- map word, see below); dctype_plan_word (a word ends in "plan" otherwise, e.g. Bauplan, which may be architectural,
-- not cartographic); none. matched_word: the dc:type words that gave dctype_map_word or dctype_plan_word.
-- Map word (whole words of the lower-cased dc:type, 2026-12-01, after a check found picture postcards among the
-- substring matches on "karte"): Karte / Karten alone or compound-final (Landkarte, Seekarte, Altkarte) unless the
-- compound ends in one of the excluded card words of the regex below (Postkarte, Ansichtskarte, Archivkarte, Spielkarte,
-- Eintrittskarte, Karteikarte, Motivkarte, Visitenkarte …: cards, not maps; Weltpostkarte counts as Postkarte); Kartenwerk, Kartenskizze,
-- Kartenentwurf; words starting with Kartogra-, Kartograf-, Cartogra-, Kartier-; Atlas, Globus, Stadtplan alone or
-- compound-final (Schulatlas, Erdglobus, Innenstadtplan; not Atlasseide).
WITH agent_names AS (
    SELECT obj_id, node_uri, min(label) AS label FROM statements
    WHERE class = 'Agent' AND property = 'prefLabel' AND label IS NOT NULL GROUP BY ALL
),
names AS (
    SELECT s.sector, s.obj_id, coalesce(a.label, s.label) AS nm
    FROM statements s LEFT JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')
    UNION ALL
    SELECT s.sector, s.obj_id, a.label
    FROM statements s JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'Event' AND s.property = 'P11_had_participant'
),
parts AS (
    SELECT sector, obj_id, nm, trim(p) AS part
    FROM (SELECT sector, obj_id, nm, unnest(regexp_extract_all(nm, '\(([^()]*)\)', 1)) AS p
          FROM names WHERE nm LIKE '%(%)%')
),
dc_types AS (
    SELECT obj_id, string_agg(DISTINCT label, ' | ' ORDER BY label) AS dc_types
    FROM statements WHERE class = 'ProvidedCHO' AND property = 'dcType' AND label IS NOT NULL
    GROUP BY obj_id
),
recs AS (SELECT DISTINCT sector, obj_id FROM parts WHERE part = 'Zeichner'),
words AS (
    SELECT r.sector, r.obj_id, o.mediatype, o.hierarchy_type, coalesce(d.dc_types, '(none)') AS dc_types,
           regexp_extract_all(lower(coalesce(d.dc_types, '')), '[a-zäöüß]+') AS w
    FROM recs r JOIN objects o ON o.sector = r.sector AND o.obj_id = r.obj_id
    LEFT JOIN dc_types d ON d.obj_id = r.obj_id
),
matched AS (
    SELECT *,
           list_filter(w, x -> (regexp_matches(x, 'karten?$')
                                AND NOT regexp_matches(x, '(post|ansichts|ansicht|kartei|eintritts|eintrits|einlass|archiv|spiel|visiten|speise|speisen|menü|getränke|wein|essen|glückwunsch|gruß|tisch|fahr|mitglieds|mitglied|einladungs|lebensmittel|brot|zucker|kleider|muster|motiv|werbe|reklame|brief|trauer|beileids|kondolenz|dank|dankes|danksagungs|kenn|ausweis|identitäts|legitimations|steuer|lohnsteuer|kontroll|zahl|zähl|telefon|ehren|nummern|geschäfts|firmen|registrier|gewinnspiel|gewinnspielteilnahme|delegierten|bestell|tanz|klapp|besitzstands|spenden|beitrags|verlobungs|hochzeits|geburtstags|gedenk|erinnerungs|schmuck|fahndungs|platz|arbeits|bord|spruch|sammel|autogramm|knopf|antwort|personal|bezugs|wahl|geld|kredit|loch|programm|seifen|bewerber|begleit|lager|stempel|quartier|empfehlungs|termin|kur|porträt|paket|geschenk|stimm|park|vordruck|konfirmations|kommunion|jugendherbergs|berechtigungs|quittungs|teilnehmer|melde|versicherungs|kabinett|vertreter|avis|drucksachen|kunstdruck|druckgrafik|weihnachts|neujahrs|neujahr|oster|jubiläums|speicher|bastel|abonnement|abonnenten|konzert|tribüne|wahrsage|haushalts|verpflegungs|wohnungs|ereignis|textil|tuch|farb|farben|foto|bild|künstler|schlaf|kuss|hut|namenstag|silberhochzeits|goldhochzeits|anmeldungs|benachrichtigungs|wahlbenachrichtigungs|mitteilungs|bestätigungs|betreuungs|abrechnungs|erkennungs|pass|trenn|unfallschutz|handwerks|handwerk|wäscheknopf|blech|aufstell|aufklapp|stab|spar|streik|kandidaten|nachweis|wettbewerbs|zieh|ehrenmitglieds|gelegenheits|andenken|kindergeburtstags|lebenszeichen|hochzeitsmenü|kriegsgefangenen|verwundeten|arbeitslosen|wehrstamm|einreihungs|reichskleider|drahtfunkmelde|zeitfahr|zugfahr|beifalls|agitations|fest|tagungs|potpourri|kartoffel|koch|rechen|wortbild|ausstellungsfalt|werbefalt|musterfalt|gewichte|camping|fahrrad|tourismus|riesen|web|druck|unfallschutz)karten?$'))
                               OR regexp_matches(x, '^karten(werke?|skizze|entwurf)$')
                               OR regexp_matches(x, '^(kartogra|kartograf|cartogra|kartier)')
                               OR regexp_matches(x, '(atlas|atlanten|globus|globen|stadtplan|stadtpläne)$')) AS map_words,
           list_filter(w, x -> regexp_matches(x, 'pl[aä]ne?$')) AS plan_words
    FROM words
),
tagged AS (
    SELECT sector, mediatype, hierarchy_type, dc_types,
           CASE WHEN hierarchy_type = 'htype_019' THEN 'htype_019'
                WHEN len(map_words) > 0 THEN 'dctype_map_word'
                WHEN len(plan_words) > 0 THEN 'dctype_plan_word'
                ELSE 'none' END AS map_signal,
           CASE WHEN len(map_words) > 0 THEN array_to_string(list_sort(list_distinct(map_words)), ', ')
                WHEN len(plan_words) > 0 THEN array_to_string(list_sort(list_distinct(plan_words)), ', ') END
               AS matched_word
    FROM matched
)
SELECT t.map_signal, t.matched_word, t.sector, sl.sector_label, t.mediatype, m.mediatype_label, t.hierarchy_type,
       h.htype_label, t.dc_types, count(*) AS n_records
FROM tagged t
LEFT JOIN sector_labels sl ON sl.sector = t.sector
LEFT JOIN mediatype_labels m ON m.mediatype = t.mediatype
LEFT JOIN htype_labels h ON h.hierarchy_type = t.hierarchy_type
GROUP BY ALL
ORDER BY t.map_signal, n_records DESC
