-- event_types_by_sector: every event type per sector (LIDO and other type URIs): records and events, events
-- with an agent, place or time-span link, share of the sector's records, with English and German label.
-- An event = one Event node of a record (class Event, grouped by obj_id + node_uri); its type = hasType.
-- agent = P11_had_participant (in the full layer exactly as many rows as Agent.wasPresentAt);
-- place = happenedAt; date = occuredAt (a time-span link; whether it resolves is not checked).
-- Labels: data/reference/lido-event-types.csv (LIDO Terminology; run from the gemea folder);
-- non-LIDO type URIs (e.g. eventType/creation) and untyped events ('(none)') have no label.
-- Event nodes without any property leave no statements and are not counted.
WITH ev AS (
    SELECT sector, obj_id, node_uri,
           coalesce(any_value(target_uri) FILTER (WHERE property = 'hasType'), '(none)') AS event_type,
           bool_or(property = 'P11_had_participant') AS has_agent,
           bool_or(property = 'happenedAt') AS has_place,
           bool_or(property = 'occuredAt') AS has_date
    FROM statements
    WHERE class = 'Event'
    GROUP BY ALL
),
sector_records AS (
    SELECT sector, count(*) AS sector_records FROM objects GROUP BY sector
),
lido AS (
    SELECT uri, label_en, label_de
    FROM read_csv('data/reference/lido-event-types.csv', header = true)
)
SELECT ev.sector, ev.event_type, lido.label_en, lido.label_de,
       count(DISTINCT ev.obj_id) AS records,
       round(count(DISTINCT ev.obj_id) / any_value(sr.sector_records)::DOUBLE, 6) AS share_of_sector_records,
       count(*) AS events,
       count(*) FILTER (WHERE has_agent) AS events_with_agent,
       count(*) FILTER (WHERE has_place) AS events_with_place,
       count(*) FILTER (WHERE has_date) AS events_with_date,
       any_value(sr.sector_records) AS sector_records
FROM ev
JOIN sector_records sr USING (sector)
LEFT JOIN lido ON lido.uri = ev.event_type
GROUP BY ev.sector, ev.event_type, lido.label_en, lido.label_de
ORDER BY ev.sector, events DESC
