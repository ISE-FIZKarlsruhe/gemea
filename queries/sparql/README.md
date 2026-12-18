# queries/sparql/

SPARQL queries against the GEMEA endpoint, one `.rq` file per query, grouped by topic.

## 1. Run a query

The endpoint answers HTTP GET (POST gives 405).
Send the file as the `query` parameter and ask for TSV or JSON:

```bash
curl -sS -G https://gemea.ise.fiz-karlsruhe.de/sparql \
     -H 'Accept: text/tab-separated-values' \
     --data-urlencode query@queries/sparql/eswc-2027/u1_goethe_museum_by_type_v2.rq
```

Use `Accept: application/sparql-results+json` for JSON.
The query editor of the Linked Data browser, <https://gemea.ise.fiz-karlsruhe.de/shmarql/>, runs the same queries interactively.
The endpoint stops a query after 30 seconds (HTTP 504); queries over all 27.5 million objects may need a `LIMIT` or a narrower pattern.

## 2. Endpoint notes

- `graph/mocho` names objects `https://gemea.ise.fiz-karlsruhe.de/mocho/<uid>` and holds `mocho:sector`; `graph/ddbedm` names them `http://www.deutsche-digitale-bibliothek.de/item/<uid>`. Joins across the two rewrite the IRI on the uid.
- `edm:Event` nodes in `graph/ddbedm` are shared across records, so per-event counts from the graph mix records.

## 3. Topics

| Folder | Queries |
|---|---|
| [eswc-2027/](eswc-2027/) | `u1_goethe_museum_by_type_v2`, `u2_goethe_museum_records_v2`: the museum use cases of the ESWC 2027 resource paper (objects with Goethe as creator in the Museum sector, by type and as records) |
| [mocho-cqs/](mocho-cqs/) | competency-question queries, file name `<CQ>_<graph>[_v<revision>].rq`, the newest revision per CQ and graph (74 files for 66 CQs); `CQ08-0005_ddbedm_v2` (languages of Goethe's Faust) is the use case of the ESWC 2027 resource paper. The `graph/mocho` creator queries match `mocho:hasCreator` and need the creator patch (`patches/` of the download folder) |
| [site-cq-samples/](site-cq-samples/) | `s1_ludwig_ii_mocho`, `s2_stuttgart_images_mocho`, `s3_stuttgart_images_ddbedm`, `s4_thomas_mann_creator_mocho`: the sample queries of the competency-question page of the GEMEA site, each a count for one CQ with fixed values |

The `*_mocho_v20*` queries, `CQ08-0005_ddbedm_v2`, `CQ08-0007_ddbedm_v3` and `CQ11-0003_ddbedm_v3` were run on the v2.0 index. `CQ08-0002_ddbedm`, `CQ08-0006_ddbedm_v2` and `CQ08-0007_mocho_v20_v3` exclude parts with `FILTER NOT EXISTS`, which can return no rows on the v2.0 index; revisions are planned. All other queries in `mocho-cqs/`, including `CQ02-0010_mocho_v2` (written for the earlier `graph/mocho` model), were last run on the index before v2.0 (December 2026) and may give other counts, or none, on v2.0.
