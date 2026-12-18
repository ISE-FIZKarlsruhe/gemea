-- s3_event_type_view_summary: per sector 3 provider and portal event label ("Ereignis"), the events and the EDM
-- event types they carry, summed from the compare_event_type_view.py output on s3.sqlite (2026-11-28).
-- edm_types = EDM types of the by_position pairs; view_events counts every Ereignis value, paired or not.
SELECT provider_name,
       view_label,
       sum(events) AS view_events,
       sum(events) FILTER (WHERE pairing = 'by_position') AS paired_events,
       string_agg(DISTINCT replace(edm_type, 'http://terminology.lido-schema.org/', ''), '; ')
           FILTER (WHERE pairing = 'by_position') AS edm_types
FROM read_csv_auto('data/processed/s3-sqlite-check/s3_event_type_view_20261128.csv')
WHERE view_label <> '(unpaired)'
GROUP BY ALL
ORDER BY provider_name, view_events DESC
