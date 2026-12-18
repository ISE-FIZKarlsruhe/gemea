# scripts/

Two pipelines build GEMEA from the DDB metadata; release and quality tools package and check their output:

- **Transform** (`transform/`): DDB-EDM records → MOCHO-aligned N-Quads in the named graphs `graph/ddbedm`, `graph/mocho` and `graph/prov`.
- **GND Werk linking** (`py/`, `werk-linking/`): titles of library records → GND Works → N-Quads in `graph/work`, with the provenance of each linking run in `graph/prov`.
- **Release and quality** (`py/`, [`../quality/shacl/`](../quality/shacl/)): release files with checksums and VoID/DCAT, counts of the N-Quads, and the SHACL shapes of the quality inventory.

| Requirements | For |
|---|---|
| [`../requirements-transform.txt`](../requirements-transform.txt) | the transform runtime |
| [`../requirements-linking.txt`](../requirements-linking.txt) | GND Werk linking (Flair and torch for step 1) |
| [`../requirements.txt`](../requirements.txt) | the config generators and the Goethe-Faust scripts |
| [`../requirements-quality.txt`](../requirements-quality.txt) | the SHACL shapes and their runners in `quality/shacl/` (pyshacl, rdflib) |

Run every script from the repository root. Tests:

```bash
python -m pytest scripts/transform/tests scripts/tests scripts/py/tests scripts/werk-linking/tests quality/shacl/tests -q
bash scripts/tests/test_run_gemea_transform.sh
```

---

## Transform

A Python package (`python -m transform`) that converts DDB-EDM JSONL or SQLite records to N-Quads and a DuckDB `werk_staging` table. Usage, inputs, outputs and the full-corpus drivers: [`transform/README.md`](transform/README.md).

| Folder | Contents |
|---|---|
| `transform/` | the package: dispatch, emitters, loaders, prescan, merge; agent resolution and roles (`agent_resolution.py`, `agent_roles.py`); `make_ereignis_lookup.py` writes `lookup_ereignis_event_type.csv` from `../data/reference/lido-event-types.csv` |
| `transform/run/` | drivers for the full corpus and one sector, progress monitor, server venv |
| `transform/tools/` | N-Quads helpers: split by graph, fix IRIs, merge statistics, count internal DDB IDs used as node IRIs in `graph/mocho` (`count_mocho_node_iris.py`); `oracle_*.py`: one per transform fix, each compares a run before and after the fix with the expected counts and writes a CSV (tests in `transform/tests/test_oracle_*.py`) |
| `transform/config_gen/` | generators of the lookup tables below |
| `transform/tests/` | pytest suite and fixtures |
| `analysis/build_agent_link_table.py` | builds the agent link table the transform reads with `--agent-links`: agent names → URI from the Agent `prefLabel` rows of the analysis Parquet, into one DuckDB file (`link_table` with the labels that have exactly one valid URI, plus `link_tiers`, `agent_label_uri`, `rejected_uris` and `build_info`); `--dry-run`, `--force`. Tests: `tests/test_build_agent_link_table.py` |

The Goethe-Faust test corpus is in [`../goethe-faust/`](../goethe-faust/). The transform and the config generators find it through `GOETHE_FAUST_DIR`, which defaults to a sibling checkout; in this repository run `export GOETHE_FAUST_DIR=$PWD/goethe-faust` first.

### Lookup tables (`../config/transform/`)

| File | Purpose |
|---|---|
| `lookup_htype_doco_rico.csv`, `.json` | hierarchy type → MOCHO, RDA or RiC-O class (the name is historical: MOCHO v2.0 writes no DoCO classes) |
| `lookup_mediatype_class.csv` | (sector, media type) → whether the hierarchy type decides, and the W and M classes |
| `lookup_class_prop_alignment.csv` | (target class, EDM property) → target property |
| `lookup_agent_role.csv` | role string of an agent → RDA property, WEMI level and MOCHO hub fallback |
| `audio_type2class.json` | audio dc:type → class |
| `lido_event_types.csv` | LIDO event type → agent and place predicates (RDA, VRA, RiC-O, DC fallback) |
| `lookup_ereignis_event_type.csv` | label of the DDB view field "Ereignis" → LIDO event type |
| `lookup_vocnet.csv` | DDB vocnet IRIs (sectors, media types, hierarchy types) with English and German labels |

### Config generators (`transform/config_gen/`)

| Script | Writes |
|---|---|
| `profile_edm_fields.py` | which EDM and DC properties the Goethe-Faust records use (input of the alignment) |
| `align_ddbedm_to_mocho.py` | the DDB-EDM → MOCHO property alignment |
| `gen_agent_alignment_rows.py` | the agent rows of `lookup_class_prop_alignment.csv` |

---

## GND Werk linking

Links DDB library records to the GND Work they manifest, from their titles and authors.

```
s2_meta.parquet                       library sector, from python -m transform.prescan
  │  py/filter_de_content.py          step 0: content records in German, Middle High German, Low German or Latin
  ▼
s2_meta_de_content.parquet
  │  py/extract_werk_spans.py         step 1: title spans (ISBD rule, volume rule, Flair WORK_OF_ART); GPU
  ▼
werk_spans.jsonl
  │  py/link_gnd_local.py             step 2: candidate Works from the local GND tables, title and author rules
  │  py/merge_link_parts.py           when step 2 ran in parts
  ▼
werk_links.csv
  │  py/collect_run_provenance.py     the run's provenance record
  │  werk-linking/write_werk_rdf.py   links as N-Quads and the run's PROV-CRED provenance
  ▼
gnd-work-links-<run-id>.nq, prov-<run-id>.nq
  │  werk-linking/load_nq_qlever.py   into a running QLever server, without a rebuild
  ▼
graph/work, graph/prov
```

Each script's header gives its usage, inputs, outputs and assumptions. Every script that writes has `--dry-run`, except `filter_de_content.py`.

### Steps (`py/`)

| Script | Purpose |
|---|---|
| `../werk-linking/staging_input.py` | The transform's Werk staging table (`*-werk-staging.duckdb`) → the input of step 1, ordered by `ddb_obj_id`: creators from the staging table, contributors from the analysis Parquet (`--analysis-root`), GND URIs in https form, and the sector, hierarchy type, `edm:hasType`, `dcterms:issued` and `dc:date` values step 2 uses to route playbills to a performance link; `--dry-run`, `--force`. Tests: `werk-linking/tests/test_staging_input.py` |
| `filter_de_content.py` | Step 0: keep the content records (non-content hierarchy types dropped) whose language is `ger`, `gmh`, `nds` or `lat`; writes `s2_meta_de_content.parquet` and a summary CSV |
| `extract_werk_spans.py` | Step 1: title spans from the ISBD rule, a volume rule and Flair `WORK_OF_ART`, plus names and DDB authors, one JSON line per record of a linked type group; shards over GPUs, resumes by chunk, `--merge` joins the shards |
| `t10_rule_baseline.py` | The ISBD title rule step 1 loads; checked against its SHA-256, so it is kept byte for byte |
| `werk_link_rules.py` | Shared rules: title and name normalisation, search terms, author sources, decision rules, type groups, resume helpers, run ID. Not run itself |
| `gnd_jsonld_to_parquet.py` | Converts the GND Work, person and corporate body JSON-LD dumps to the Parquet tables step 2 reads, with a manifest of checksums |
| `link_gnd_local.py` | Step 2: links each record's title spans to GND Works from the local tables; baseline decision: exact title, agreeing author, one Work; resumes by chunk; records commit, checksums and settings in `run.json` |
| `merge_link_parts.py` | Joins the outputs of step 2 run on parts of one step 1 file; stops if the parts differ in commit, tables or settings |
| `link_gnd_bikidata.py` | Step 2 through a bikidata full-text index instead of local tables (alternative linker; `test_link_gnd_local.py` imports its test backend) |

### Evaluation (`py/`)

| Script | Purpose |
|---|---|
| `sample_werk_links.py` | Seeded random samples per link status into one labelling workbook (DDB and GND links, label drop-downs, run sheet) |
| `werk_links_precision.py` | Strict and lenient precision with Wilson 95 % intervals from a labelled workbook, overall and per type group; cause counts for error sheets |
| `werk_links_coverage.py` | Status counts of a links CSV by type group, author source, matched span source, truncation and candidate count |
| `count_no_candidate.py` | Breakdown of the records without a candidate Work |
| `count_function_word_spans.py` | Title spans whose search term holds only function words, by span source |
| `count_werk_linking_types.py`, `count_werk_type_pairs.py` | Hierarchy types and dc:type values of the input against the GND Work classes; the basis of the type groups |
| `isbd_probe_goethe_faust.py`, `flair_work_of_art_probe.py` | Probes of the ISBD rule and of Flair on sample titles; no GND queries |

### RDF and provenance

| Script | Purpose |
|---|---|
| `py/collect_run_provenance.py` | The provenance record of one run (`host-facts` on the GPU host; `record` and `counts` where the run's files are) |
| `werk-linking/write_werk_rdf.py` | One finished run → `gnd-work-links-<run-id>.nq` (`graph/work` plus one path graph per span method), `prov-<run-id>.nq` (`graph/prov`) and a JSON of checksums and counts |
| `werk-linking/run_files.py`, `ner.py`, `linking.py`, `handcheck.py`, `nquads.py` | Modules of the writer: run files, span side, linking side, hand check, N-Quads terms. Not run themselves |
| `werk-linking/precision_by_path.py` | Precision per path graph from a labelled sample, for the hand check triples |
| `werk-linking/count_nq.py` | Counts of N-Quads files: triples, predicates, classes per graph, Works per combination of path graphs |
| `werk-linking/check_work_links.py` | All records one run linked to a given GND Work, with DDB and GND metadata, for checking one Work by hand |
| `werk-linking/label_work_4766057_0.py` | Labels for `check_work_links.py --labels` for GND Work 4766057-0; an example, valid for that Work only |
| `werk-linking/load_nq_qlever.py` | Loads N-Quads files into a running QLever server in `INSERT DATA` batches, counting each graph before and after |

`werk-linking/` is a folder of modules run by path (its name has a hyphen). `write_werk_rdf.py` reads `werk_link_rules.py` at the commit a run was made with, through git; that commit must be in the repository it runs in.

### GND as SPARQL (`sh/`)

| Script | Purpose |
|---|---|
| `setup_gnd_qlever.sh` | Converts the GND JSON-LD authority files to N-Triples, builds a QLever index and starts a local SPARQL server on port 7001 |

---

## Release and quality

### Release files and counts (`py/`)

| Script | Purpose |
|---|---|
| `build_graphs_release.py` | One transform run → the files of a graphs release: one gzipped N-Quads file per named graph, `SHA256SUMS`, `MANIFEST.json` (transform commit, input checksum, MOCHO version, checksums), `void.ttl` (VoID and DCAT), the run statistics and, with `--ids`, the sorted object IDs; example: [`../releases/graphs-v2.0-goethe-faust/README.md`](../releases/graphs-v2.0-goethe-faust/README.md); with `--from-sums SHA256SUMS --graph-counts CSV` it writes only `void.ttl` for a release served from the transform's own files, reading no N-Quads (example: [`../releases/graphs-v2.0/void.ttl`](../releases/graphs-v2.0/void.ttl)) |
| `alignment_to_sssom.py` | The DDB-EDM → MOCHO alignment the transform reads (`config/transform/lookup_class_prop_alignment.csv`) as one SSSOM/TSV mapping set → [`../mappings/gemea-ddbedm-mocho.sssom.tsv`](../mappings/gemea-ddbedm-mocho.sssom.tsv): one class mapping per EDM class and target class, one property mapping per lookup row with a target property, `skos:closeMatch` throughout, class context and WEMI level in extension slots; validate with `sssom validate` (`requirements-dev.txt`) |
| `nq_graph_class_counts.py` | Lines per named graph and `rdf:type` classes per graph of an N-Quads file, to record a run and compare it with an earlier one |
| `nq_predicate_object_kinds.py` | Lines of chosen predicates per named graph and object kind (IRI, blank node, literal), to measure the output before and after a fix |
| `prov_line_profile.py` | The `graph/prov` lines the transform writes for a JSONL input, per part and predicate, with duplicates within a record and distinct lines across records |
| `inventory_vocab_terms.py` | The vocabulary terms an N-Quads file uses as properties and classes, with the vocabulary files that define each |

Tests: `scripts/py/tests/` and `scripts/tests/test_inventory_vocab_terms.py`.

### Quality shapes ([`../quality/shacl/`](../quality/shacl/))

| File | Purpose |
|---|---|
| `ddb-quality-shapes.shacl.ttl` | One SHACL shape per row of the quality inventory: `CORTEX-NN` for wrong values, `DDBEDM-NN` for wrong or missing connections |
| `run_shacl_tests.py` | Checks every shape against its fixtures in `fixtures/` (conforming and violating examples) |
| `validate_records.py` | Validates every record on its own, `graph/ddbedm` and `graph/mocho` separately, in resumable shards; `merge` writes the reports and the per-row summaries of a release |
