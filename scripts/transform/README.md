# scripts/transform/

Reference transform for the mocho ingest pipeline, developed on the goethe-faust corpus
(115,432 DDB records) and run on the full GeMeA corpus. Converts DDB-EDM JSONL or SQLite to
mocho-aligned N-Quads and a DuckDB werk_staging table for GND Werk linking.
Moved here from goethe-faust on 2026-11-15.

---

## Package structure

| Module | Contents |
|---|---|
| `constants.py` | IRIs, prefix table, dispatch tables, path defaults, type aliases |
| `utils.py` | N-Quads formatting, URI minting, value normalisation |
| `loaders.py` | CSV/JSON config loaders |
| `emitters.py` | Triple emitters: ddbedm passthrough, mocho alignment, PROV-O, werk_staging |
| `transform.py` | `transform_record` — per-record orchestration |
| `agent_resolution.py` | Agent values for graph/mocho: bare-prefix repair, name matching, link table |
| `agent_roles.py` | Role parts of creator and contributor values → RDA object variant or MOCHO hub |
| `__main__.py` | CLI entry point (`python -m transform`) |
| `merge.py` | `python -m transform merge` — concat .nq shards, merge DuckDB + stats |
| `sqlite_export.py` | `export()` — sequential SQLite → JSONL export for bulk runs |
| `prescan.py` | Pass 1 prescan (`python -m transform.prescan`) — PROV-O shared nodes, label DBs, per-sector Parquet |
| `werk_groups.py` | Werk-linking type groups, copied from the linker; decide which records go to `werk_staging` and which GND classes each row lists |
| `merge_parquet.py` | `python -m transform merge_parquet` — concat per-sector `*_meta.parquet` files |
| `make_ereignis_lookup.py` | `python -m transform.make_ereignis_lookup [--force] [--check]` — writes `config/transform/lookup_ereignis_event_type.csv` from `data/reference/lido-event-types.csv` (tests `tests/test_event_type_view.py`) |

| Folder | Contents |
|---|---|
| `run/` | Drivers: `run_gemea_transform.sh` (full corpus), `run_gemea_dryrun.sh`, `run-transform-sector.sh`, `monitor_transform.sh`, `setup_venv.sh` (server venv from `requirements-transform.txt`) |
| `tools/` | N-Quads helpers: `split_nq.py`, `fix_nq_iris.py`, `merge_stats.py`, `count_mocho_node_iris.py` (internal-ID terms in graph/mocho; tests `tests/test_count_mocho_node_iris.py`), `oracle_view_fields.py` (oracle CSV: view-field run stats against the saved SQL, per-graph line counts and ordered / order-free hashes against a base run; tests `tests/test_oracle_view_fields.py`), `oracle_ddbedm_text.py` (oracle: run diff, `ddbedm_text_with_resource` against the SQL bounds, `DDBEDM-14` before/after; tests `tests/test_oracle_ddbedm_text.py`), `oracle_event_scoped_iri.py` (oracle: Event subjects and links before/after, per-predicate line counts, graph/mocho and graph/prov hashes, run stats against a base run; tests `tests/test_oracle_event_scoped_iri.py`), `oracle_event_type_view.py` (oracle: `event_type_view` counters against the saved SQL plus the record-level divergences it lists (repeated Event entries), graph/ddbedm and graph/prov hashes, graph/mocho predicates and stats blocks that may change; tests `tests/test_oracle_event_type_view.py`), `oracle_rico_dc.py` (oracle: graph/mocho as a line multiset after the expected mapping, RiC-O title and identifier line counts, graph/ddbedm and graph/prov hashes; tests `tests/test_oracle_rico_dc.py`), `oracle_rda_object_variant.py` (oracle: graph/mocho as a line multiset after mapping canonical RDA properties with IRI objects to their object variants, RDA line counts by object kind, `dispatch.rda_object_variant`, the role-conflict range, graph/ddbedm and graph/prov hashes; tests `tests/test_oracle_rda_object_variant.py`), `oracle_ddb_namespace.py` (oracle: graph/ddbedm as a line multiset after mapping `ddb:aggregationEntity` and `ddb:hierarchyPosition` to their `ddb:edm/` forms, base line counts against the saved SQL, graph/mocho and graph/prov hashes, the `ddbedm_vocab` stats; tests `tests/test_oracle_ddb_namespace.py`), `oracle_prov_graph_size.py` (oracle: graph/ddbedm and graph/mocho line counts, ordered and multiset hashes against a base run, the graph/prov counts from the `py/prov_line_profile.py` CSVs before and after, repeated non-binary graph/prov lines, the graph/prov run counters; tests `tests/test_oracle_prov_graph_size.py`), `oracle_subject_only.py` (oracle: graph/ddbedm and graph/prov hashes, a graph/mocho line diff attributed to records and checked against the records whose `subject_only_changed_*` counters are above 0, the werk_staging row diff, the `agent_label` and `contributor_event` stats; writes an oracle, a per-record and a changed-lines CSV; tests `tests/test_oracle_subject_only.py`), `oracle_rule_c.py` (oracle: graph/ddbedm and graph/prov hashes, the graph/mocho line diff against the values where the rule simulation has L ≠ N, agent-node lines only of those links, the werk_staging diff, the `agent_label` stats and the 2IZ7S7B4 and MY4DAFKL examples; tests `tests/test_oracle_rule_c.py`), `oracle_prescan_bulk.py` (oracle: `compare` checks two prescan outputs, the four DuckDB tables as sorted row sets and schemas, the Parquet byte for byte, the regen output as sorted lines and its multi-dataset log line; `bench` times the Arrow inserts against the old `executemany` statements; tests `tests/test_oracle_prescan_bulk.py`) |
| `config_gen/` | Generators of the lookup tables in `config/transform/`: `align_ddbedm_to_mocho.py`, `profile_edm_fields.py`, `gen_*.py` (run on the Mac with the full `requirements.txt`) |
| `tests/` | pytest suite and fixtures |

Lookup tables live in `config/transform/` at the gemea root. The Goethe-Faust test corpus stays in the goethe-faust repo; `GOETHE_FAUST_DIR` (default: the sibling checkout `../goethe-faust`) points to it.

---

## Pipeline

### Development / goethe-faust corpus

```
$GOETHE_FAUST_DIR/data/items-all-goethe-faust.json   JSONL input
config/transform/*.csv / *.json                      dispatch + alignment tables
          │
          ▼
  python -m transform   (from scripts/)
          │
          └── output/transform/YYYYMMDD_HHMMSS/
                  <stem>.nq                   N-Quads (all named graphs)
                  <stem>-werk-staging.duckdb  DuckDB werk_staging table
                  <stem>-stats.json           run statistics
                  <stem>-agent-role-dispatch.csv  role predicates (not with --role-lookup none)
                  <stem>-agent-role-values.csv    role outcomes of creator/contributor values
                  <stem>-errors.jsonl         per-record errors
                  <stem>.log                  run log
```

Run-stats keys under `records` that count data repairs and losses (summed across shards by `merge.py`):

- `uri_blank`: URI values with a blank inside, repaired per rule `uri_blank_r1_id_repeated` … `uri_blank_r7_escaped`.
- `timespan`: the object → time-span link of graph/mocho: `nodes_written`, `nodes_photography` (photography as fallback), `node_empty` (resolved time span without a bound), `link_dangling` (event links of any type to a time span with no node; equals the SHACL `DDBEDM-17` result count), `link_dangling_origin` (of these, production, creation or publication events: hub links lost), `obj_id_invalid`, and `by_sector`. Prescan logs its own `link_dangling_origin` per sector.
- `mocho_iri`: graph/mocho IRIs for internal IDs: `minted_agent`, `minted_place`, `minted_concept`, `minted_physicalthing` (nodes with `prov:wasDerivedFrom`, per record), `unindexed` (resource IDs with no node in the record, minted by slot class), `dropped_source`, `dropped_thumbnail` (bare WebResource targets), `dropped_other` (values pointing to a TimeSpan, Event, WebResource or Aggregation ID), `dropped_unindexed` (generic-loop values with no node in the record), `id_collision`, `pt_cho_linked` and `pt_cho_self` (PhysicalThing → CHO table, `--pt-cho-links`), `current_location_dangling` (ProvidedCHO `currentLocation` parts that name no node of the record, such as `#/currentLocation/`: no line in graph/ddbedm or graph/mocho, no longer counted `unindexed`) and `current_location_text` (text-only `currentLocation` values, written on the datatype variant of `rdai:P40162` "has location of item").
- `agent_resolution`: creator, contributor and `dcPublisher` values resolved for graph/mocho (`agent_resolution.py`): `agent_bare_prefix_dropped` (bare `http(s)://d-nb.info/gnd/` parts removed), `agent_bare_prefix_other_iri` (values that kept another IRI), `agent_bare_prefix_event_matched` (values that took the one event participant whose name matches), `agent_bare_prefix_event_tie`, `agent_bare_prefix_kept_literal`, `agent_bare_prefix_empty_name` (nothing written), `agent_link_resolved_<creator|contributor>_<gnd_number|gnd_hyphen|ddb_org>` (`--agent-links` hits), `agent_link_t4_kept_literal`, `agent_link_form_skipped` (uri_form not in `--agent-link-forms`), `agent_link_unresolved`, `agent_resolved_duplicate` (resolved IRI the property already has). The top-level `agent_links` block names the table, the loaded forms and its `build_info`.
- `agent_label`: creator and contributor names without a usable IRI. First rule C: the name against the `$` text of the record's other `creator`, `contributor` and `dcPublisher` values that carry an IRI, cascade exact → comma_order → value_nb on both sides: `record_match_<creator|contributor>_<exact|comma_order|value_nb>` (one target: that IRI, with the record's own Agent node), `record_tie_<…>` (several targets: literal, no name match, no link table). Else the match against the record's GND-with-ID and DDB-organisation Agents: `match_<creator|contributor>_<exact|comma_order|value_nb>` (the first step of the cascade that found exactly one target), `tie_<…>` (several targets: literal, no link table), `miss_<…>` (on to `--agent-links`). One count per value with a name: `record_match_*` + `record_tie` + `match_*` + `tie` + `miss` = values in scope, per property. Narrow rule: a candidate is dropped only if the record uses its target only as a subject (`dcSubject`, `dcTermsSubject`, `dcTermSubject`), never as an agent (CHO `creator`, `contributor` or `dcPublisher` resource, or `P11_had_participant` of any Event), it is a check-digit GND ID, and it is not in the corpus agent set (`--agent-uris`): `subject_only_dropped` and `subject_only_kept` (once per record whose values reach the name match; both 0 without `--agent-uris`), `subject_only_changed_<creator|contributor>` (values whose outcome or target the drop changed). The top-level `agent_uris` block names the file, its row count and the check-digit keys held.
- `contributor_event`: contributor values with an IRI by the LIDO event types of their participant: `contributor_event_<none|types_1|types_2plus>_<source>` (no event, one type, two or more types) and `contributor_event_props_2plus_<source>` (written with two or more specific properties); source = `delivered`, `matched` (name match) or `resolved` (bare-prefix participant or link table). A participant of several types gets every specific property of the record's column; fallback types (no row in `lido_event_types.csv`, or a `dc:contributor` cell) count only when no type is specific.
- `agent_roles` (`agent_roles.py`; `null` under `--role-lookup none`): the lookup read, value outcomes (`role_linked`: a role on a GND-with-ID, DDB-organisation or resolved IRI; `role_unlinked`: a role part but no such IRI; `role_on_hold`, `role_deferred`: Widmungsempfänger / Dedikator and Digitalisierung, written without a role; `literal_kept`: linked values that keep their delivered string as `dc:creator` / `dc:contributor` because a non-date part is unmatched; `role_part_unmatched`: values with such a part), value × predicate pairs by `source` (`role_string` = RDA object variant on its level, `hub_fallback` = MOCHO hub, `event_type_tiebreak` = Stifter decided by an event), and `pairs_role_wins_conflict` (the role replaced a different class-specific property; `dcterms:` and `rico:` links stay next to the role). Per sector the same counts are in `<stem>-agent-role-dispatch.csv` (`sector, target_class, source, predicate, role_wins_conflict, n_pairs, n_values, n_records`) and `<stem>-agent-role-values.csv` (`sector, outcome, n_values`). A merged duplicate value counts as a value of its own. An agent node without a `prefLabel` takes the name with brackets dropped, with or without the role step.
- `event_type_view`: events typed from the portal view field "Ereignis" (`flex_mus_neu_100`) for graph/mocho: `records_all_unknown` (every event "Unknown event" `lido00003`), `records_paired` (as many values as events), `pairing_skipped_more`, `pairing_skipped_fewer`, `pairing_skipped_none` (of fewer: no value), `events_from_view` (exact label match), `events_no_exact_match`, `order_risk_records` (paired, two or more events and distinct values), and `by_type` {LIDO notation: events}.
- `view_edition` and `view_part_of`: the portal view fields "Ausgabe" (`flex_bibl_005`) and "Erschienen in" (`flex_bibl_004`) written on the object in graph/mocho: `records` (records with a line), `values` (lines written, one per distinct value per record), `empty_skipped` (value entries that are not a non-blank string).

Run-stats key `dispatch.audio_speech_override` (`--stats dispatch` or `full`; summed by `merge.py` and `tools/merge_stats.py`): group-A mt001 records typed `aco:AudioManifestation` instead of `mo:MusicalManifestation` because a subject text (`dcSubject`, `dcTermsSubject` or the `prefLabel` of their Concept) holds a term of `speech_subject_terms`.

Run-stats key `dispatch.rda_object_variant`: graph/mocho lines written with an RDA object variant (`…/Elements/<set>/object/P<n>`) in place of the canonical RDA element property, because the object is an IRI; counted as the emitters write them, before the GND pass drops a copy (`gnd_scheme_duplicate_dropped`).

Run-stats key `dispatch.dc_identifier_iri_as_anyuri` (`--stats dispatch` or `full`): graph/mocho `dc:identifier` lines whose value was an IRI and is written as an `xsd:anyURI` literal instead, since `dc:identifier` is a datatype property in MOCHO v2.0. A GND IRI is written in its https form there. Plain-string identifiers stay plain literals; graph/ddbedm keeps the IRI object. `dispatch.dc_identifier_internal_id_as_literal`: `dc:identifier` values whose `resource` is a bare internal ID, written as the delivered ID in a plain literal, never as the minted GeMeA IRI.

**graph/prov**. Per record, the CHO gets `prov:wasDerivedFrom` its source record `https://api.deutsche-digitale-bibliothek.de/2/items/<ref>/source/record`, `dcterms:isPartOf` its edm-set `urn:ddbedm:edm-set:<dataset>:<schema-token>:<mapping-version>:<revision>` (only when all three are filled), `prov:generatedAtTime`, and `dcterms:references <ddb:item/<ref>>` only when `ref` ≠ item-id; without an edm-set it keeps `prov:wasAttributedTo` the XSLT and `owl:versionInfo "<revision>"` as far as they exist. No `rdf:type prov:Entity` on the CHO and no `dcterms:hasVersion`. Shared nodes, written once per run: edm-set (`prov:wasAttributedTo` the XSLT, `owl:versionInfo`, `prov:wasDerivedFrom` the dataset), XSLT agent `urn:ddbedm:xslt:<schema-token>:<mapping-version>` (label from [`data/reference/ddb-source-schema-tokens.csv`](../../data/reference/ddb-source-schema-tokens.csv), `owl:versionInfo`), dataset, DDB, provider, and the two graph-level lines (`<graph/ddbedm> dcterms:subject gnd:4033560-4`, `<graph/mocho> prov:wasDerivedFrom <graph/ddbedm>`). Shared facts, one line per distinct value: the source record's `rdf:type prov:Entity`, `dcterms:isPartOf` each dataset and `dcterms:conformsTo` each source type that is an IRI, and the Dataset's `dcterms:type` each such type. The binary lines stay on the source record, each distinct line once per record. A source type not in the token table stops the run (exit 1). IRI checks: an `href` must match `items/<id>/source/record`, and `provider-uri`, binary `kind` and `local_pathname` must be absolute IRIs with no character illegal in N-Triples; a failing value skips that one triple. Run-stats keys in `dispatch` (`--stats dispatch` or `full`): `prov_iri_skipped_href`, `prov_iri_skipped_provider_uri`, `prov_iri_skipped_rights`, `prov_iri_skipped_local_pathname`, and, in a run without `--prov-db`, `prov_source_multi_dataset` (source records with more than one dataset) and `prov_dataset_multi_type` (datasets with more than one type); with `--prov-db` the last two are logged by phase 0.5 instead.

Top-level run-stats key `ddbedm_text_with_resource` (summed by `merge.py` and `tools/merge_stats.py`): values with a `resource` and a `$` that is non-empty after trimming, per `<EntityType>.<key>`; graph/ddbedm writes the IRI(s) and then the `$` literal on the same predicate, so each counted value gives one literal more than before.

`<stem>` is the input filename without extension (e.g. `items-all-goethe-faust.json` → `items-all-goethe-faust`), or the value of `--stub` if provided. Each invocation creates a new timestamped run directory. Use `--outdir` to override.

### Full GeMeA corpus (Option C parallel)

Three-phase pipeline. Phase 0 (prescan) runs all 7 sectors in parallel to build
shared DuckDB files and per-sector Parquet. Phase 0.5 generates `prov-shared.nq`
from the completed `prov.duckdb`. Phase 1+2 (export + transform) runs with
read-only access to those shared files.

`prov.duckdb` holds `prov_entities` (shared nodes with their stored columns, among them the raw
dataset ID, mapping version and revision) and `prov_facts` (`subject_uri, kind, value` rows for the shared facts,
appended in batches during the scan). Phase 0.5 writes both, the facts from a `SELECT DISTINCT` read in chunks.
A `prov.duckdb` from an older prescan is refused by prescan, phase 0.5 and the workers (exit 1:
delete it and rerun phase 0); a worker also exits 1 when `--prov-db` cannot be read. `run_gemea_transform.sh`
waits on each prescan and stops before phase 0.5 if one failed.

```
s1.sqlite ─┐                           prov.duckdb            ─┐
s2.sqlite ─┤  prescan (phase 0,        concept_labels.duckdb    ├─ shared (read-only in phase 1+2)
  ...      ─┤  all in parallel)        agent_labels.duckdb    ─┘
sN.sqlite ─┘                           sN_meta.parquet (per sector)

                                        ↓ phase 0.5 (once, after all prescan done)
                                        python -m transform.prescan regen
                                        → prov-shared.nq  (full PROV-O entity triples)

s1.sqlite ─┐                          s1/ (.nq + .duckdb)  ─┐
s2.sqlite ─┤  sqlite_export + transform  s2/ (.nq + .duckdb)  ─┤  cat → merged.nq
  ...      ─┤  (pipelined per sector,    ...                  ─┤  duckdb → merged.duckdb
sN.sqlite ─┘   all in parallel)       sN/ (.nq + .duckdb)  ─┘
                                        + prov-shared.nq included in final merge
```

```bash
ROOT=gemea
CFG=$ROOT/config/transform
SQLITE=$ROOT/data/sqlite
EXPORT=/tmp/gemea-export

for n in 1 2 3 4 5 6 7; do
  (
    PYTHONPATH=$ROOT/scripts python -m transform.sqlite_export \
      --db  $SQLITE/s${n}.sqlite \
      --out $EXPORT/s${n}.jsonl \
    && \
    PYTHONPATH=$ROOT/scripts python -m transform \
      --jsonl  $EXPORT/s${n}.jsonl \
      --outdir $ROOT/output/transform/gemea/s${n} \
      --stats dispatch \
      --alignment $CFG/lookup_class_prop_alignment.csv \
      --lido      $CFG/lido_event_types.csv \
      --htype     $CFG/lookup_htype_doco_rico.csv \
      --mediatype $CFG/lookup_mediatype_class.csv \
      --audio     $CFG/audio_type2class.json
  ) &
done
wait

# merge
cat $ROOT/output/transform/gemea/s*/*.nq > $ROOT/output/transform/gemea/merged.nq
```

For the production run use `run/run_gemea_transform.sh`.

## Named graphs

| Graph IRI | Content |
|---|---|
| `https://gemea.ise.fiz-karlsruhe.de/graph/ddbedm` | Verbatim EDM passthrough; keys without a mapped predicate are written under the `ddbedm:` namespace and counted in the stats (`ddbedm_unmapped_keys`); a value with both a `resource` and a `$` text gives the IRI(s) and the text literal on the same predicate (`ddbedm_text_with_resource`); bare IDs become `urn:ddbedm:<id>`, except bare Event IDs, which are scoped by their record as `urn:ddbedm:<object-id>:<event-id>`, links included: DDB reuses one event ID in records whose events differ |
| `https://gemea.ise.fiz-karlsruhe.de/graph/mocho` | mocho-aligned triples (class dispatch, property alignment incl. `mocho:hierarchyType`, agents, places); IRI agents on `dc:creator`, `dc:contributor`, `dc:publisher` are written on the `dcterms:` counterparts; a canonical RDA element property with an IRI object is written as its object variant, a literal keeps the canonical IRI; GND IRIs as `https://d-nb.info/gnd/` (`graph/ddbedm` keeps the delivered scheme); from the record's portal `view` block, "Ausgabe" as `rdam:P30107` "has edition statement" and "Erschienen in" as `rdam:P30020` "is part of manifestation" (RDA datatype variants, plain literals as delivered); in a record whose events are all "Unknown event" (`lido00003`), each event takes its type from the view field "Ereignis" at the same position, by exact match in `lookup_ereignis_event_type.csv`, when there are as many values as events (graph/ddbedm keeps `lido00003`) |
| `https://gemea.ise.fiz-karlsruhe.de/graph/prov` | PROV-O Layer 1 provenance chain |

`werk_staging` rows are written to DuckDB, not to the N-Quads file. Columns: `ddb_obj_id`, `cho_uri`, `target_class`, `dc_title`, `dc_alternative`, `dc_created`, `creator_uris`, `creator_literals`, `type_group`, `gnd_classes`, and for Werk linking `sector` (1–7), `htype` (the CHO's first hierarchyType code) `has_type` (every hasType value as delivered, in order), `has_type_label` (per hasType value the prefLabels of the record's Concept it references, else its literal; in order), `dc_date` (every dc:date text, in order) and `dc_issued` (every dcterms:issued text, in order; both `[]` if none, `lang` not kept). `dc_created` is the first plain-string dc:date (the name is historical). `merge.py` refuses shards whose werk_staging columns differ, and the CLI refuses an existing werk_staging file with other columns.

## Inputs

| File | Description |
|---|---|
| `$GOETHE_FAUST_DIR/data/items-all-goethe-faust.json` | DDB-EDM JSONL; one JSON object per line |
| `$GOETHE_FAUST_DIR/data/ids-all-goethe-faust.txt` | 32-char DDB object IDs; passed via `--ids` to filter JSONL |
| `config/transform/lookup_mediatype_class.csv` | `(sector, mediatype)` → class dispatch |
| `config/transform/lookup_htype_doco_rico.csv` | `htype_code` → rdf:type IRIs |
| `config/transform/lookup_class_prop_alignment.csv` | `(target_class, edm_prop)` → mocho property |
| `config/transform/lookup_agent_role.csv` | Bracket role string → RDA member, level and MOCHO hub, with conditions (`Zeichner` map signal, `Stifter` event tiebreak) and status (`hold`); read by `--role-lookup` |
| `config/transform/lookup_ereignis_event_type.csv` | "Ereignis" label → LIDO event-type URI: the `label_de` of every LIDO concept except "Unknown event" and the six non-indexing concepts; generated by `make_ereignis_lookup.py`, loaded at startup |
| `config/transform/lido_event_types.csv` | LIDO event URI → agent predicates per WEMI level, and the event place of a Work-level record (`rdaw_place_prop`); no VRA columns since MOCHO v2.0 |
| `config/transform/audio_type2class.json` | `dc:type` → audio group (A/B/C) for mt001 dispatch; top-level `speech_subject_terms`: a group-A record whose subject text holds one of these terms as a whole word is typed `aco:AudioManifestation`, not `mo:MusicalManifestation` |

## CLI

Run from the `scripts/` directory. Full argument list: `python -m transform --help`.

| Group | Arguments |
|---|---|
| I/O | `--jsonl FILE`, `--ids FILE`, `--outdir DIR`, `--stem STR` |
| Config | `--alignment`, `--lido`, `--htype`, `--mediatype`, `--audio`, `--schema-tokens` (source schema → token and XSLT label prefix, default `data/reference/ddb-source-schema-tokens.csv`; also on `transform.prescan`), `--pt-cho-links` (optional PhysicalThing → CHO link table CSV: `physicalthing_id`, `cho_id`, `status`; only `linked` rows are used), `--agent-links` (optional agent link table, DuckDB from `scripts/analysis/build_agent_link_table.py`, read-only; needs the DuckDB version that built it) and `--agent-link-forms` (uri_forms that resolve; default `gnd_number,ddb_org`), `--agent-uris` (optional corpus agent set, DuckDB table `agent_labels(uri, label)` as the prescan writes it, read-only; only its check-digit GND keys are held; a missing file or table, 0 rows or an unreadable file exits 1; without it the narrow rule drops nothing and the log warns once), `--role-lookup` (agent role lookup CSV, default `config/transform/lookup_agent_role.csv`; `none` writes no role lines and no extra `dc:` literals; a missing column, an unknown level or a member without an object variant exits 1) |
| Stats | `--stats none\|basic\|dispatch\|full` (default: `basic`) |
| Logging | `--log-level DEBUG\|INFO\|WARNING\|ERROR`, `--debug` |
| Development | `--limit N` |

**Stats recommendation**: `--stats dispatch` for full-corpus runs; `--stats full --limit 50000`
for vocabulary coverage data.

## Merging shards

After a parallel run, merge all per-worker outputs into combined files:

```bash
python -m transform merge /data/ddb/gemea/mocho-transform/20260508_1200xxxx
```

Finds all `*.nq`, `*-werk-staging.duckdb`, `*-stats.json` and `*-agent-role-{dispatch,values}.csv` under the run directory
recursively, merges them, and deletes the shards only after all merges succeed.

| Output | Default path |
|---|---|
| N-Quads | `<out_base>/combined.nq` |
| DuckDB werk_staging | `<out_base>/werk-staging-merged.duckdb` |
| Stats | `<out_base>/combined-stats.json` |
| Agent roles | `<outdir>/<stem>-agent-role-dispatch.csv`, `<outdir>/<stem>-agent-role-values.csv` (counts summed by key) |

Override with `--nq`, `--db`, `--stats`. DuckDB merge is skipped if `duckdb` is not
installed (shard files retained).

---

```bash
# full corpus, default stats
python -m transform

# full corpus, dispatch stats (recommended for production)
python -m transform --stats dispatch

# first 500 records, debug logging
python -m transform --limit 500 --debug

# vocabulary coverage sample
python -m transform --limit 50000 --stats full

# explicit output directory
python -m transform --outdir ../output/transform/dev

# custom ID filter
python -m transform --ids ../data/ids-sample.txt
```

## Tests

```bash
# from project root
.venv/bin/python -m pytest scripts/transform/tests/ -q
```

193 unit tests (2026-11-15, with duckdb installed) covering loaders, class dispatch, N-Quad formatting, PROV node
construction, creator/contributor dispatch, the class fallback, and prescan extraction
(agents, dates, dc_type/dc_subject structs, lang split, sector/mediatype int, DuckDB
label writes). Uses actual config CSVs — no mocking.

