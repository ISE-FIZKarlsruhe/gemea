-- view_collection_fields: portal view fields whose display name names a collection (Sammlung, Bestand, Kollektion,
-- Teilsammlung, collection, Fonds, Konvolut, Nachlass), per sector, with field_key and field_name
--. Run with --root data/analysis.
-- Match = case-insensitive regexp 'samml|bestand|kollekt|collection|fonds|konvolut|nachlass' on field_name (block 'view').
WITH v AS (
    SELECT r.obj_id, o.sector, r.field_key, r.field_name, trim(r.value) AS val
    FROM record_fields r JOIN objects o USING (obj_id)
    WHERE r.block = 'view' AND regexp_matches(lower(r.field_name), 'samml|bestand|kollekt|collection|fonds|konvolut|nachlass')
      AND nullif(trim(r.value), '') IS NOT NULL
)
SELECT v.sector, (SELECT sector_label FROM sector_labels l WHERE l.sector = v.sector) AS sector_label,
       field_key, field_name, count(DISTINCT obj_id) AS n_records, count(DISTINCT val) AS n_distinct_values,
       arg_min(val, hash(obj_id)) AS example_value
FROM v GROUP BY v.sector, field_key, field_name
ORDER BY v.sector, n_records DESC;
