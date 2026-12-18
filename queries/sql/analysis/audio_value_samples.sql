-- audio_value_samples: up to 4 example audio records (objects.mediatype 1 = mt001 Audio) per sector × dc:type
-- value, with title, subjects and agents, for the observations in
-- Records are picked by hash(obj_id), a fixed pseudo-random order, not a random sample.
-- dc_type: the record's dcType labels, sorted and joined with ' | '. Run with --root data/analysis.
WITH
audio AS (
    SELECT sector::INTEGER AS sector, obj_id FROM objects WHERE mediatype = 1
),
st AS (
    SELECT s.obj_id, s.property, s.label FROM statements s SEMI JOIN audio a ON a.obj_id = s.obj_id
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('dcType', 'title', 'dcSubject', 'creator', 'contributor')
),
per_record AS (
    SELECT a.sector, st.obj_id,
           string_agg(DISTINCT label, ' | ' ORDER BY label) FILTER (WHERE property = 'dcType') AS dc_type,
           string_agg(DISTINCT label, ' | ' ORDER BY label) FILTER (WHERE property = 'title') AS title,
           string_agg(DISTINCT label, ' | ' ORDER BY label) FILTER (WHERE property = 'dcSubject') AS subjects,
           string_agg(DISTINCT label, ' | ' ORDER BY label) FILTER (WHERE property IN ('creator', 'contributor')) AS agents
    FROM st JOIN audio a USING (obj_id)
    GROUP BY a.sector, st.obj_id
),
ranked AS (
    SELECT *, row_number() OVER (PARTITION BY sector, dc_type ORDER BY hash(obj_id)) AS rn,
           count(*) OVER (PARTITION BY sector, dc_type) AS n_records
    FROM per_record
)
SELECT sector, dc_type, n_records, rn AS sample_no, obj_id, left(title, 200) AS title,
       left(subjects, 200) AS subjects, left(agents, 300) AS agents
FROM ranked
WHERE rn <= 4
ORDER BY sector, n_records DESC, dc_type, rn;
