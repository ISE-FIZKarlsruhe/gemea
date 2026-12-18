---
nav_order: 20
---
# Data Source: From the DDB Cortex Export to Parquet

## 1. Source

The DDB distributes its cultural heritage objects through a Cortex export: one SQLite file per sector (`s1.sqlite`–`s7.sqlite`). Each file holds the objects in the table `objs`, whose `bufgz` column stores one gzip-compressed cortex JSON blob per object. The cortex JSON follows a DDB-specific EDM serialisation that differs from standard JSON-LD: it uses `$` for text values, `resource` for URI references, and camelCase field names.

Sector s2 (Library) was converted first, producing `s2_meta.parquet` (18,570,245 rows). Sectors s1 and s3–s7 followed in a later batch run with the same script.

| Sector | SQLite | Parquet |
|--------|--------|---------|
| s1 (Archive) | `s1.sqlite` | `s1_meta.parquet` |
| s2 (Library) | `s2.sqlite` | `s2_meta.parquet` |
| s3 (Monument Preservation) | `s3.sqlite` | `s3_meta.parquet` |
| s4 (Research) | `s4.sqlite` | `s4_meta.parquet` |
| s5 (Media Library) | `s5.sqlite` | `s5_meta.parquet` |
| s6 (Museum) | `s6.sqlite` | `s6_meta.parquet` |
| s7 (Other) | `s7.sqlite` | `s7_meta.parquet` |

## 2. Export pipeline

`prescan.py` is Pass 1 of the two-pass transform pipeline. It performs a single sequential scan of the sector SQLite file: for each record it decompresses the `bufgz` blob, parses the cortex JSON, collects the shared PROV-O nodes (the dataset from `dataset-id`, the DDB mapping from `mapping-version` and the source format, the edm-set, the provider from `provider-ddb-id`, and the DDB itself) and the `concept_labels` and `agent_labels` entries in memory, and builds one Parquet metadata row. Parquet rows are written in batches of 500,000 during the scan. Shared provenance facts (the source record's type, its dataset and the format it conforms to) are appended to the `prov_facts` table of `prov.duckdb` during the scan as well, in batches of 500,000 rows, each under the `prov.duckdb` lock.

After the scan, the script writes the last Parquet batch and closes the file; each sector writes its own file, so no locking is needed. Three sequential write phases then commit the rest of the shared state, each guarded by `fcntl.flock`: the last batch of facts and the shared nodes (to the `prov_entities` table) to `prov.duckdb`, then `concept_labels.duckdb` and `agent_labels.duckdb`. Once all sectors are scanned, the `regen` subcommand writes the shared provenance nodes from `prov.duckdb` to `prov-shared.nq`.

| Input / output | Path |
|---|---|
| SQLite input | `s<n>.sqlite` (`objs` table, `bufgz` column) |
| Parquet output | `s<n>_meta.parquet` (per-sector, written in batches during the scan) |
| Shared prov DB | `prov.duckdb`: `prov_facts` (during the scan) and `prov_entities` (after it), flock-guarded |
| Shared prov N-Quads | `prov-shared.nq` (written by `prescan regen` from `prov.duckdb`) |
| Shared label DBs | `concept_labels.duckdb`, `agent_labels.duckdb` (flock-guarded) |

Sectors run in parallel (one background process per sector launched by `run_gemea_transform.sh`). Each process takes the label-DB locks once, after its scan, and the `prov.duckdb` lock once per batch of facts and once for its shared nodes. There is no checkpoint or resume: a failed prescan is re-run from scratch. `run_gemea_transform.sh` runs the prescan for all seven sectors unless `--skip-prescan` is set, which skips the whole phase.

## 3. Schema

Each Parquet file contains one row per `edm:ProvidedCHO`. Fifteen columns cover identity, text, agents, dates, type/subject annotations, and three classification codes.

| Column | Type | Source |
|--------|------|--------|
| `obj_id` | string | `properties.item-id` |
| `title` | string | `ProvidedCHO.title.$` |
| `lang_title` | string | `ProvidedCHO.title.lang` |
| `lang_obj` | string | `ProvidedCHO.language` / `dcTermsLanguage` |
| `description` | list\<string\> | `ProvidedCHO.description` |
| `provider_id` | string | `provider-info.provider-ddb-id` |
| `dataset_id` | string | `properties.dataset-id` |
| `dc_type` | list\<CONCEPT_STRUCT\> | `ProvidedCHO.dcType` |
| `agents` | list\<AGENT_STRUCT\> | `ProvidedCHO.creator` / `contributor` / `dcPublisher` (or `publisher`); LIDO events |
| `dates` | list\<DATE_STRUCT\> | `ProvidedCHO.date` / `created` / `issued`; LIDO events |
| `dc_subject` | list\<CONCEPT_STRUCT\> | `ProvidedCHO.dcSubject` / `dcTermsSubject` / `dcTermSubject` |
| `hierarchy_type` | int16 | `ProvidedCHO.hierarchyType` (stripped `htype_` prefix) |
| `mediatype` | int16 | Concept URI matching `/medientyp/mt<N>` |
| `sector` | int16 | Concept URI matching `/sparte/sparte<N>` |
| `is_part_of` | bool | `ProvidedCHO.isPartOf` presence |

**Nested structs**:

- `CONCEPT_STRUCT`: `name` (string), `is_ext_uri` (bool). When `is_ext_uri=True`, `name` holds the `skos:prefLabel` resolved from a sibling `Concept` entity, not the URI itself.
- `AGENT_STRUCT`: `name` (string), `type` (string: `creation` / `publication` / `contribution` for the DC roles; for LIDO participants the event type label, such as `production` or `use`, or `unknown_event`), `is_ext_uri` (bool).
- `DATE_STRUCT`: `value` (string), `begin` (string), `end` (string), `type` (string: `creation` / `publication` / `unknown_event`).

`mediatype` and `sector` are derived by scanning the `Concept` list for URIs that contain `/medientyp/mt` or `/sparte/sparte` and parsing the trailing integer. In `dc_type` and `dc_subject`, a URI from the DDB vocabulary (`ddb.vocnet.org`) is never resolved to a label: such an entry is kept only if it carries a literal.

## 4. Field extraction notes

**Title.** Only the first element of a multi-valued `title` array is retained. Language tag comes from the same dict entry; if absent, `lang_title` is empty.

**Agents.** Three DC agent roles (`creator`, `publisher`, `contributor`) are extracted directly from the `ProvidedCHO`. LIDO-structured agents — encoded as `edm:Event` participants linked via `edm:hasMet` — are resolved through the event map and appended with the label of the event type (from a LIDO event type table), or `unknown_event` if the type is not listed. A participant without a literal name takes the label of the matching `Agent` or `Organization` entity in the record. If an agent dict carries both a literal `$` and a `resource` URI, both are preserved: `name` gets the literal and `is_ext_uri` reflects the URI.

**Dates.** Only the first `dc:date` value is kept, with type `unknown_event`, and normalised: parenthetical qualifiers (e.g., `(ca.)`) and square brackets are stripped, `yyyymmdd` strings are reformatted to `yyyy-mm-dd`, and an interval `begin/end` keeps only its start. `created` and `issued` values are kept as they are. LIDO creation and publication events are detected by matching `edm:Event.hasType` against a fixed set of LIDO event type URIs and resolving the linked `TimeSpan`.

**Concept label resolution.** For `dc_type` and `dc_subject` entries that carry a URI reference rather than a literal, the script builds a lookup map from the `Concept` entities in the same record (`about` → `prefLabel`) before extraction. Entries with an external URI but no resolvable label in the record are left out of the row; their URIs go to `concept_labels.duckdb` for a later lookup.
