-- ddbedm17_timespan_links_by_sector: `DDBEDM-17 time-span link without node`, full corpus, per sector x major mapping
-- version. Same counting as queries/sql/events/dangling_timespan_links.sql (s6 events
-- Parquet), but over the analysis statements: run with --root data/analysis.
-- event = (obj_id, node_uri) of class Event. with_link = the event has an occuredAt / occurredAt statement with a
-- target_uri. dangling = it has a link and none of its links resolves to an edm:TimeSpan node of the record
-- (target_class IS DISTINCT FROM 'TimeSpan' for all of them; same rule as goethe_faust_ddbedm_errors.sql).
-- Target kinds of the dangling links: ddbedm17_timespan_link_targets.sql.
WITH ev AS (
    SELECT sector::VARCHAR AS sector, obj_id, node_uri,
           count(*) FILTER (WHERE property IN ('occuredAt', 'occurredAt') AND target_uri IS NOT NULL) AS n_links,
           count(*) FILTER (WHERE property IN ('occuredAt', 'occurredAt') AND target_class = 'TimeSpan') AS n_resolved
    FROM statements WHERE class = 'Event'
    GROUP BY ALL
),
j AS (
    SELECT e.*, coalesce(split_part(o.mapping_version, '.', 1), '(none)') AS mapping_major,
           e.n_links > 0 AS with_link, e.n_links > 0 AND e.n_resolved = 0 AS dangling
    FROM ev e JOIN objects o USING (obj_id)
),
rows AS (
    SELECT sector, mapping_major,
           count(DISTINCT obj_id) AS records_with_events, count(*) AS events,
           count(*) FILTER (WHERE with_link) AS events_with_link,
           count(*) FILTER (WHERE dangling) AS events_dangling,
           count(DISTINCT obj_id) FILTER (WHERE dangling) AS records_with_dangling,
           min(obj_id) FILTER (WHERE dangling) AS example_obj_id
    FROM j GROUP BY GROUPING SETS ((sector, mapping_major), (sector), ())
)
SELECT r.sector::BIGINT AS sector,
       coalesce((SELECT sector_label FROM sector_labels l WHERE l.sector::VARCHAR = r.sector), 'All') AS sector_label,
       coalesce(r.mapping_major, 'all') AS mapping_major,
       records_with_events, events, events_with_link, events_dangling, records_with_dangling,
       round(events_dangling / nullif(events_with_link, 0), 4) AS share_links_dangling,
       round(records_with_dangling / nullif(records_with_events, 0), 4) AS share_records_with_dangling,
       example_obj_id
FROM rows r
ORDER BY r.sector::BIGINT NULLS LAST, r.mapping_major IS NULL, r.mapping_major;
