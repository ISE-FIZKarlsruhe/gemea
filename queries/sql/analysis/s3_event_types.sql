-- s3_event_types: event types in sector 3 (Monument protection) per provider: records and events per LIDO type,
-- with English and German label from data/reference/lido-event-types.csv.
WITH ev AS (
    SELECT o.provider_id, s.target_uri AS event_type, count(DISTINCT s.obj_id) AS n_records,
           count(DISTINCT s.obj_id || s.node_uri) AS n_events
    FROM statements s JOIN objects o ON o.obj_id = s.obj_id AND o.sector = 3
    WHERE s.sector = 3 AND s.class = 'Event' AND s.property = 'hasType'
    GROUP BY 1, 2
)
SELECT ev.*, l.label_en, l.label_de
FROM ev
LEFT JOIN read_csv_auto('data/reference/lido-event-types.csv') l ON l.uri = ev.event_type
ORDER BY provider_id, n_records DESC
