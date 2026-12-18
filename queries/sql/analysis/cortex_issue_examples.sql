-- cortex_issue_examples: the raw faulty field values of one example record per DDB-EDM cortex issue, exactly as
-- Example records = example_obj_id of cortex_issue_records.sql on the Goethe-Faust layer (smallest obj_id among
-- the affected records); CORTEX-03 = smallest obj_id with both dcTermSubject and dcTermsSubject.
-- One row per value: defect, obj_id, role (what the row shows in the example), subject class and node ID,
-- field path (statements.json_path, or view.<field_key> for portal view fields), field name, label, target.
--   CORTEX-25 internal IDs: CHO hasMet -> Event ID, and the Event's links to Agent/Place/TimeSpan IDs
--   CORTEX-24 day-count dates: view begin_time and end_time, the view "(wann)" texts and CHO date
--   CORTEX-21 event type lost: Event hasType lido00003 and the view "Ereignis" the portal shows
--   CORTEX-22 century offset: view "(wann)" text, CHO created, the TimeSpan begin and end, and the links to it
--   CORTEX-05 concatenated URIs: the concatenated target and its property (definition of ddb_issue_counts.sql)
--   CORTEX-18 alias type URIs: Event hasType alias URI, with the LIDO concept URI it stands for
--   CORTEX-03 dcTermSubject typo: the values under both keys
-- Run from the gemea folder with --root data/analysis_goethe_faust (reads data/reference/lido-event-types.csv).
WITH
ex(defect, obj_id) AS (
    VALUES ('CORTEX-25', '222NZKK63TNRLC2VETRV722VKBDSUVGL'), ('CORTEX-24', '222NZKK63TNRLC2VETRV722VKBDSUVGL'),
           ('CORTEX-21', '225STL7K4R2LPP6MIWBKY3OFPZKCOVXO'), ('CORTEX-22', '4VTG3ZUJA47JC4BPK6BFIV24FCBI27H6'),
           ('CORTEX-05', '23MBRVVDUHBFZNDCTK4SQM7KROKGVGNF'), ('CORTEX-18', '22MHIF4AFURRHLEYOIIKLENJCGLAEOLV')
),
c03 AS (
    SELECT 'CORTEX-03' AS defect, min(obj_id) AS obj_id FROM (
        SELECT obj_id FROM statements
        WHERE class = 'ProvidedCHO' AND property IN ('dcTermSubject', 'dcTermsSubject')
        GROUP BY obj_id HAVING count(DISTINCT property) = 2)
),
st AS (
    SELECT e.defect, s.* FROM statements s JOIN (SELECT * FROM ex UNION ALL SELECT * FROM c03) e USING (obj_id)
),
vw AS (
    SELECT e.defect, r.* FROM record_fields r JOIN ex e USING (obj_id) WHERE r.block = 'view'
),
alias AS (
    SELECT trim(a) AS alias_uri, uri AS concept_uri
    FROM (SELECT uri, unnest(string_split(aliases, ' | ')) AS a
          FROM read_csv('data/reference/lido-event-types.csv', header = true) WHERE aliases IS NOT NULL)
),
rows AS (
    -- CORTEX-25: hasMet to the Event ID, then the Event node's own links (ID to ID)
    SELECT defect, obj_id, 'link to internal ID' AS role, class, node_uri, json_path, property AS field_name,
           label, target_uri, 1 AS ord
    FROM st WHERE defect = 'CORTEX-25' AND class = 'ProvidedCHO' AND property = 'hasMet'
    UNION ALL
    SELECT defect, obj_id, 'internal ID node', class, node_uri, json_path, property, label, target_uri, 2
    FROM st WHERE defect = 'CORTEX-25' AND class = 'Event'
    -- CORTEX-24: the day counts and the date texts they come from
    UNION ALL
    SELECT defect, obj_id, 'day-count index date', 'view', NULL, 'view.' || field_key, field_name, value, NULL, 1
    FROM vw WHERE defect = 'CORTEX-24' AND field_key IN ('begin_time', 'end_time')
    UNION ALL
    SELECT defect, obj_id, 'date text', 'view', NULL, 'view.' || field_key, field_name, value, NULL, 2
    FROM vw WHERE defect = 'CORTEX-24' AND field_key = 'flex_mus_neu_130'
    UNION ALL
    SELECT defect, obj_id, 'date text', class, node_uri, json_path, property, label, target_uri, 3
    FROM st WHERE defect = 'CORTEX-24' AND class = 'ProvidedCHO' AND property IN ('date', 'created')
    -- CORTEX-21: the generic type and the type the portal shows
    UNION ALL
    SELECT defect, obj_id, 'event type in EDM', class, node_uri, json_path, property, label, target_uri, 1
    FROM st WHERE defect = 'CORTEX-21' AND class = 'Event' AND property = 'hasType'
    UNION ALL
    SELECT defect, obj_id, 'event type in portal view', 'view', NULL, 'view.' || field_key, field_name, value, NULL, 2
    FROM vw WHERE defect = 'CORTEX-21' AND field_key = 'flex_mus_neu_100'
    -- CORTEX-22: date text, time-span, and the path CHO -> Event -> TimeSpan
    UNION ALL
    SELECT defect, obj_id, 'date text', 'view', NULL, 'view.' || field_key, field_name, value, NULL, 1
    FROM vw WHERE defect = 'CORTEX-22' AND field_key = 'flex_mus_neu_130'
    UNION ALL
    SELECT defect, obj_id, 'date text', class, node_uri, json_path, property, label, target_uri, 2
    FROM st WHERE defect = 'CORTEX-22' AND class = 'ProvidedCHO' AND property = 'created'
    UNION ALL
    SELECT defect, obj_id, 'time-span', class, node_uri, json_path, property, label, target_uri, 3
    FROM st WHERE defect = 'CORTEX-22' AND class = 'TimeSpan' AND property IN ('begin', 'end')
    UNION ALL
    SELECT defect, obj_id, 'link to time-span', class, node_uri, json_path, property, label, target_uri, 4
    FROM st WHERE defect = 'CORTEX-22' AND ((class = 'ProvidedCHO' AND property = 'hasMet')
                                            OR (class = 'Event' AND property = 'occuredAt'))
    -- CORTEX-05: the concatenated value
    UNION ALL
    SELECT defect, obj_id, 'concatenated URIs', class, node_uri, json_path, property, label, target_uri, 1
    FROM st WHERE defect = 'CORTEX-05'
      AND target_uri LIKE 'http%http%'
      AND regexp_matches(target_uri, '^https?://.+https?://')
      AND NOT regexp_matches(regexp_extract(target_uri, '^(https?://.+?)([\s;,|]*)https?://', 1), '[?=]')
      AND regexp_matches(regexp_extract(target_uri, '^(https?://.+?)([\s;,|]*)https?://', 1), '[0-9X]/?$')
    -- CORTEX-18: the alias URI; the concept URI goes in the label column
    UNION ALL
    SELECT s.defect, s.obj_id, 'alias type URI (label = its LIDO concept)', s.class, s.node_uri, s.json_path,
           s.property, a.concept_uri, s.target_uri, 1
    FROM st s JOIN alias a ON a.alias_uri = s.target_uri
    WHERE s.defect = 'CORTEX-18' AND s.class = 'Event' AND s.property = 'hasType'
    -- CORTEX-03: values under the misspelt and the correct key
    UNION ALL
    SELECT defect, obj_id, CASE property WHEN 'dcTermSubject' THEN 'misspelt key' ELSE 'correct key' END,
           class, node_uri, json_path, property, label, target_uri,
           CASE property WHEN 'dcTermSubject' THEN 1 ELSE 2 END
    FROM st WHERE defect = 'CORTEX-03' AND class = 'ProvidedCHO'
      AND property IN ('dcTermSubject', 'dcTermsSubject')
)
SELECT defect, obj_id, role, class AS subject_class, node_uri AS subject_node, json_path AS field_path,
       field_name, label AS value_label, target_uri AS value_target
FROM rows
ORDER BY CASE defect WHEN 'CORTEX-25' THEN 1 WHEN 'CORTEX-24' THEN 2 WHEN 'CORTEX-21' THEN 3 WHEN 'CORTEX-22' THEN 4
                     WHEN 'CORTEX-05' THEN 5 WHEN 'CORTEX-18' THEN 6 ELSE 7 END,
         ord, field_path, value_label, value_target
