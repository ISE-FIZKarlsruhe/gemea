-- hasmet_event_iri_forms: the form of the IRIs that ProvidedCHO hasMet points to, per sector and mapping version,
-- and whether the Event node they name has any value. Question:
-- DDB's own event namespace http://www.deutsche-digitale-bibliothek.de/event/time/… looks new; does it come
-- with a particular (lower) mapping version?
--   form          ddb_event_time  http://www.deutsche-digitale-bibliothek.de/event/time/…
--                 ddb_event_other http://www.deutsche-digitale-bibliothek.de/event/… (not /time/)
--                 event_token     event/<word> (no host)
--                 bare_id         a 32-character DDB hash ID
--                 other           anything else
--   mapping_version  objects.mapping_version, '(none)' when empty
--   n_links / n_objects        hasMet values and records
--   n_links_event_filled       links whose Event node has at least one statement (type, place, time or
--                              participant) in the record; an Event with only null fields has no statements row
-- Run with --root data/analysis.
WITH links AS (
    SELECT s.obj_id, s.sector::INTEGER AS sector, coalesce(nullif(o.mapping_version, ''), '(none)') AS mapping_version,
           s.target_uri,
           CASE
               WHEN s.target_uri LIKE 'http://www.deutsche-digitale-bibliothek.de/event/time/%' THEN 'ddb_event_time'
               WHEN s.target_uri LIKE 'http://www.deutsche-digitale-bibliothek.de/event/%' THEN 'ddb_event_other'
               WHEN s.target_uri LIKE 'event/%' THEN 'event_token'
               WHEN regexp_matches(s.target_uri, '^[A-Z0-9]{32}$') THEN 'bare_id'
               ELSE 'other'
           END AS form
    FROM statements s JOIN objects o USING (obj_id)
    WHERE s.class = 'ProvidedCHO' AND s.property = 'hasMet' AND s.target_uri IS NOT NULL
),
filled AS (
    SELECT DISTINCT obj_id, node_uri FROM statements WHERE class = 'Event'
)
SELECT l.sector, l.mapping_version, l.form,
       count(*) AS n_links,
       count(DISTINCT l.obj_id) AS n_objects,
       count(f.node_uri) AS n_links_event_filled,
       min(l.obj_id) AS example_obj_id,
       min(l.target_uri) AS example_target
FROM links l LEFT JOIN filled f ON f.obj_id = l.obj_id AND f.node_uri = l.target_uri
GROUP BY ALL
ORDER BY l.sector, l.mapping_version, l.form;
