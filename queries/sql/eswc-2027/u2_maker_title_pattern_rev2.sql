-- ESWC 2027 use case 2 (revision 2, sector from mocho:sector): of the museum records that name Goethe as creator or contributor
-- (u2 TSV), count those whose title has the form "<maker>: Johann Wolfgang von Goethe", which marks Goethe as
-- the person depicted, not the maker. Records are counted once (DISTINCT cho), whatever their roles.
-- Input: data/processed/eswc-2027/u2_goethe_museum_records_v2.tsv (QLever TSV: header ?cho ?role ?dctype ?title;
-- literals in "..." with an optional @lang or ^^type). Run:
--   duckdb -csv < queries/sql/eswc-2027/u2_maker_title_pattern_rev2.sql > data/processed/eswc-2027/u2_maker_title_pattern_rev2_20261218.csv
WITH r AS (
  SELECT "?cho" AS cho,
         regexp_replace("?title", '^"(.*)"(@[A-Za-z-]+|\^\^<[^>]*>)?$', '\1') AS title
  FROM read_csv('data/processed/eswc-2027/u2_goethe_museum_records_v2.tsv',
                delim = '\t', header = true, quote = '', all_varchar = true)
)
SELECT count(DISTINCT cho) AS records_all,
       count(DISTINCT cho) FILTER (WHERE regexp_matches(title, '^[^:]+:\s*Johann Wolfgang von Goethe\s*$')) AS records_maker_pattern
FROM r;

-- Example titles of the pattern, and whether the Bovy title is among them.
WITH r AS (
  SELECT "?cho" AS cho,
         regexp_replace("?title", '^"(.*)"(@[A-Za-z-]+|\^\^<[^>]*>)?$', '\1') AS title
  FROM read_csv('data/processed/eswc-2027/u2_goethe_museum_records_v2.tsv',
                delim = '\t', header = true, quote = '', all_varchar = true)
)
SELECT DISTINCT title, title LIKE 'Bovy, Jean François Antoine:%' AS is_bovy
FROM r WHERE regexp_matches(title, '^[^:]+:\s*Johann Wolfgang von Goethe\s*$')
ORDER BY is_bovy DESC, title LIMIT 10;
