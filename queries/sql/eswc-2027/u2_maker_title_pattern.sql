-- ESWC 2027 use case 2: of the museum records that name Goethe as creator or contributor
-- (u2 TSV), count those whose title has the form "<maker>: Johann Wolfgang von Goethe", which marks Goethe as
-- the person depicted, not the maker. Records are counted once (DISTINCT cho), whatever their roles.
-- Input: data/processed/eswc-2027/u2_goethe_museum_records_20261217.tsv (QLever TSV: header ?cho ?role ?dctype ?title;
-- literals in "..." with an optional @lang or ^^type). Run:
--   duckdb -csv < queries/sql/eswc-2027/u2_maker_title_pattern.sql > data/processed/eswc-2027/u2_maker_title_pattern_20261217.csv
WITH r AS (
  SELECT "?cho" AS cho,
         regexp_replace("?title", '^"(.*)"(@[A-Za-z-]+|\^\^<[^>]*>)?$', '\1') AS title
  FROM read_csv('data/processed/eswc-2027/u2_goethe_museum_records_20261217.tsv',
                delim = '\t', header = true, quote = '', all_varchar = true)
)
SELECT count(DISTINCT cho) AS records_all,
       count(DISTINCT cho) FILTER (WHERE regexp_matches(title, '^[^:]+:\s*Johann Wolfgang von Goethe\s*$')) AS records_maker_pattern
FROM r;
