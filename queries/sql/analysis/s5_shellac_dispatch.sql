-- s5_shellac_dispatch: sector 5 audio (mt001) records with dc:type "Schellackplatte", which the transform types
-- mo:MusicalManifestation (audio_type2class.json group A); how many carry a speech word in title, subject or
-- description (Rede, Ansprache, Vortrag, Gedicht, Rezitation, Lesung, Hörspiel, Sprechplatte), and one example id
-- per group.
WITH shellac AS (
  SELECT DISTINCT s.obj_id FROM statements s
  JOIN objects o ON o.obj_id = s.obj_id AND o.sector = 5
  WHERE s.sector = 5 AND s.class = 'ProvidedCHO' AND o.mediatype = 1
    AND s.property = 'dcType' AND s.label = 'Schellackplatte'
), speech AS (
  SELECT DISTINCT s.obj_id FROM statements s JOIN shellac USING (obj_id)
  WHERE s.sector = 5 AND s.class = 'ProvidedCHO'
    AND s.property IN ('title', 'dcSubject', 'dcTermsSubject', 'description')
    AND regexp_matches(lower(s.label), '\b(rede|ansprache|vortrag|gedicht|rezitation|lesung|hörspiel|sprechplatte)\b')
)
SELECT 'all shellac (mt001, s5)' AS grp, count(*) AS n_records, min(obj_id) AS example_obj_id FROM shellac
UNION ALL
SELECT 'with a speech word', count(*), min(obj_id) FROM speech
UNION ALL
SELECT 'without a speech word', count(*), min(obj_id) FROM shellac WHERE obj_id NOT IN (SELECT obj_id FROM speech);
