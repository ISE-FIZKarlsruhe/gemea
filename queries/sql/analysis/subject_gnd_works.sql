-- subject_gnd_works: can dc:subject / dcterms:subject URIs align records to GND Work records?
-- Per sector and GND class: records and statements whose ProvidedCHO subject URI is a GND URI that is an
-- entity of the GND work file (data/gnd/parquet/gnd_work_classes.parquet, built from werk.nt for Werk linking).
-- Rows '(any GND subject)' = any d-nb.info/gnd URI as subject; '(any work-file class)' = union of the classes.
-- Subject = properties dcSubject and dcTermsSubject (the same URI usually sits in both; counted once per record).
-- GND id = the part after 'gnd/' (http and https, trailing slash ignored). Run from the gemea folder.
WITH subj AS (
    SELECT DISTINCT sector, obj_id, regexp_extract(target_uri, 'd-nb\.info/gnd/([0-9X-]+)', 1) AS gnd_id
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('dcSubject', 'dcTermsSubject')
      AND target_uri LIKE '%d-nb.info/gnd/%'
),
subj_ok AS (SELECT * FROM subj WHERE gnd_id <> ''),
works AS (SELECT gnd_id, class AS gnd_class FROM read_parquet('data/gnd/parquet/gnd_work_classes.parquet')),
sector_records AS (SELECT sector, count(*) AS sector_records FROM objects GROUP BY sector),
rows AS (
    SELECT sector, '(any GND subject)' AS gnd_class, obj_id, gnd_id FROM subj_ok
    UNION ALL
    SELECT s.sector, '(any work-file class)', s.obj_id, s.gnd_id FROM subj_ok s SEMI JOIN works w USING (gnd_id)
    UNION ALL
    SELECT s.sector, w.gnd_class, s.obj_id, s.gnd_id FROM subj_ok s JOIN works w USING (gnd_id)
)
SELECT r.sector, r.gnd_class,
       count(DISTINCT r.obj_id) AS records,
       round(count(DISTINCT r.obj_id) / any_value(sr.sector_records)::DOUBLE, 6) AS share_of_sector_records,
       count(DISTINCT r.gnd_id) AS distinct_gnd_ids,
       any_value(sr.sector_records) AS sector_records
FROM rows r JOIN sector_records sr USING (sector)
GROUP BY r.sector, r.gnd_class
ORDER BY r.sector, records DESC;
