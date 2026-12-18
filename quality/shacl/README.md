# DDB quality shapes

## 1. Purpose

These are the SHACL shapes for the 25 rows of the GEMEA data-quality inventory, one shape per row.
Release 2.0 belongs to the GEMEA graphs v2.0; the shapes and one validation report per graph ship with the Goethe-Faust reference build ([`../../releases/graphs-v2.0-goethe-faust/`](../../releases/graphs-v2.0-goethe-faust/)).

- Shapes: [ddb-quality-shapes.shacl.ttl](ddb-quality-shapes.shacl.ttl).
- Fixtures: [fixtures/](fixtures/), one Turtle file per row with conforming and violating nodes; where a shape's query scans the whole record graph (`CORTEX-08`, `CORTEX-12`, `CORTEX-22`), each violating record sits alone in its own file (`*-bad.ttl`, `cortex-22-part.ttl`, `-quarter`, `-third`). Fixtures built from real records carry their DDB obj_ids; node IDs containing `FIXTURE` are made up.
- Test harness: [run_shacl_tests.py](run_shacl_tests.py).
- Corpus runner: [validate_records.py](validate_records.py), tests in [tests/](tests/) (§6).
- Each shape carries `dcterms:identifier` = row ID, which the report writer copies into `shacl_results.defect_id`; `rdfs:label` = "ID label"; `rdfs:comment` = stage and pipeline step.
- Stages: V0 = the source records (counted by SQL), V1 = the DDB-EDM graph of one record as the transform writes it, V2 = its MOCHO graph, B = a corpus-wide batch query.

## 2. Shapes

| **Row** | **Label** | **Stage** | **Construct** | **What It Checks** | **Tested** | **Caveat** |
|---|---|---|---|---|---|---|
| `CORTEX-05 concatenated URIs` | concatenated URIs | V1, step 1 | Core: `sh:not` + `sh:pattern`; `sh:maxCount 1` on `edm:isShownAt` (warning) | IRI value with a second `http(s)://` not after `/ = ? &`, on the 13 predicates the row names | yes (pyshacl 0.40.2) | Emitter splits space-separated URIs, so that case shows only as two `edm:isShownAt`; EDM 0..1 for `isShownAt` to verify |
| `CORTEX-18 LIDO alias type URIs` | LIDO alias type URIs | V1, step 1 | Core: `sh:not` + `sh:in` (33 alias URIs) | `edm:Event` `edm:hasType` is a LIDO alias URI | yes (pyshacl 0.40.2) | `sh:in` in Core does what `sh:sparql` + `VALUES` would. Per-record trace of an aggregate defect, so warning |
| `CORTEX-21 event type lost` | event type lost | none (stub) | deactivated Core shape, `sh:Info` | would mark `lido00003 Unknown event` events as candidates only | yes (pyshacl 0.40.2) | Defect needs the portal view or source LIDO; not checkable on V1 |
| `CORTEX-25 internal IDs instead of URIs` | internal IDs instead of URIs | V1, step 1 | Core: `sh:not` + `sh:pattern "^urn:ddbedm:"` on the focus node | non-CHO node identified by a bare ID minted as `urn:ddbedm:` | yes (pyshacl 0.40.2) | `sh:nodeKind` cannot tell `urn:ddbedm:` from HTTP; one result per node, oracle counts records |
| `DDBEDM-06 hasMet event tokens` | hasMet event tokens | V1, step 2 | Core: `sh:class edm:Event` | every `edm:hasMet` value is an `edm:Event` node in the record | yes (pyshacl 0.40.2) | Also fails hasMet to existing non-Event nodes: up to 9,910 more than the row |
| `DDBEDM-10 unlinked Events` | unlinked Events | V1, step 2 | Core: `sh:or` (`sh:inversePath edm:hasMet` + `sh:qualifiedMinCount 1` of `edm:ProvidedCHO`; or `sh:closed` with only `rdf:type`) | Event not linked by a CHO, unless it has no property besides about | yes (pyshacl 0.40.2) | |
| `DDBEDM-15 one agent several nodes` | one agent several nodes | V1, step 3 | SHACL-SPARQL | two `edm:Agent` nodes in one record with equal normalised `skos:prefLabel` ("Surname, Forename" → "Forename Surname", lower case) | yes (SELECT via rdflib) | The row is per record (not across records). Heuristic; row not counted, so no oracle |
| `CORTEX-01 occuredAt typo` | occuredAt typo | V1 + V2, step 1 | Core: `sh:maxCount 0` | no `edm:occuredAt` or `ddbedm:occuredAt` left after the emitter fix | yes (pyshacl 0.40.2) | Zero check; the fixes are counted at V0 |
| `CORTEX-03 dcTermSubject typo` | dcTermSubject typo | V1 + V2, step 1 | Core: `sh:maxCount 0` | no `ddbedm:dcTermSubject` left after the emitter drop | yes (pyshacl 0.40.2) | Zero check; the drops are counted at V0 |
| `CORTEX-07 GND prefix without ID` | GND prefix without ID | V1, step 3 | Core: `sh:not` + `sh:pattern` | agent, subject, type and place link value (incl. `edm:currentLocation`, `dc:type`, `edm:hasType`, `dcterms:spatial`) or Agent node is `http(s)://d-nb.info/gnd/` with no ID | yes (pyshacl 0.40.2) | Covers place and type links too |
| `CORTEX-08 space in URI` | space in URI | V1, step 1 | SHACL-SPARQL (per CHO), warning; zero check after the emitter fix | no rest of a URI cut at a space is left: neither an unresolved value (`owl:sameAs <118621041>`) nor a `urn:ddbedm:` link whose ID is the tail of an http(s) IRI in the record | yes (pyshacl 0.40.2); also on the real emitter output of F3VJO6 (4 values) and 3 other records (none) | One wrong URI, not two IDs; the emitter drops and counts the rest. Needs one record per graph; a bare ID without scheme is a false positive |
| `CORTEX-09 dcPublisher key` | dcPublisher key | V1 + V2, no step | Core: `sh:maxCount 0` | no `ddbedm:dcPublisher` left after the mapping to `dc:publisher` | yes (pyshacl 0.40.2) | Zero check; mappings counted at V0 |
| `CORTEX-11 identifier holds URL` | identifier holds URL | V1, no step | Core: `sh:not` + `sh:pattern` | `dc:identifier` on the CHO starts with `http(s)://` | yes (pyshacl 0.40.2) | Partial: no allow list for resolver URLs (Handle, DOI, URN) yet; warning |
| `CORTEX-12 GND http and https` | GND http and https | V1 + B, step 3 | SHACL-SPARQL (per CHO); B query in the .ttl comment | one GND ID under both `http://` and `https://` in one record | yes (pyshacl 0.40.2) | Needs one record per graph; the corpus-wide side is batch B only |
| `CORTEX-13 fused agent label` | fused agent label | V1, no step | Core: `sh:not` + `sh:pattern` | Agent `skos:prefLabel` with a lower-case letter directly before an upper-case one | yes (pyshacl 0.40.2) | Heuristic: McCartney, DuBois are false positives |
| `CORTEX-20 repeated value in one literal` | repeated value in one literal | V1, step 1 | Core: `sh:pattern` with back-reference `\1` | a text of 8+ characters repeated in one literal of `dcRights` (fallback `ddbedm:dcRights`), `dc:rights`, `dc:title`, `dc:publisher` | yes (pyshacl 0.40.2) | Back-references: check Jena and rudof; long genuine repetitions still flagged |
| `CORTEX-22 century offset in time-span` | century offset in time-span | V1, step 1 | SHACL-SPARQL | `dcterms:created` century text vs the record's TimeSpan begin, with every tendency window of the century-offset SQL check | yes (pyshacl 0.40.2) | Needs one record per graph; one result per text and TimeSpan pair (SQL: per record); portal field "(wann)" not in V1 |
| `CORTEX-24 day-count index dates` | day-count index dates | none (stub) | deactivated Core `sh:maxCount 0` | would only confirm the portal index dates stay out of the RDF | yes (pyshacl 0.40.2) | Not in the RDF; SQL oracle only |
| `DDBEDM-02 string-typed links` | string-typed links | V1, no step | Core: `sh:nodeKind sh:IRI`, info | `edm:wasPresentAt` and `edm:occurredAt` hold IRIs, not literals | yes (pyshacl 0.40.2) | Row probably not a defect; the row's concern (resource typed as string) is invisible on V1 |
| `DDBEDM-04 literal-only agent context` | literal-only agent context | V1, step 2 | Core: `sh:nodeKind sh:IRI` | Agent `gndo:placeOfBirth`, `placeOfDeath`, `professionOrOccupation` are links | yes (pyshacl 0.40.2) | Partial: a lost source GND URI is invisible; warning |
| `DDBEDM-14 parallel paths` | parallel paths | V1, step 2 | SHACL-SPARQL, two node shapes for one row | agent case (`gqsh:DDBEDM-14`, warning): both paths present, no shared target or name; concept case (`gqsh:DDBEDM-14-concept`, info): `dc:type` and `edm:hasType` IRIs share none | yes (pyshacl 0.40.2) | Names folded like the SQL where SPARQL allows; creators with a resource lose their name in the emitter (false positives) |
| `DDBEDM-16 location ID without node` | location ID without node | V1, no step | SHACL-SPARQL | an `edm:currentLocation` IRI that is not http(s) names a node of the record (typed or not) | yes (pyshacl 0.40.2) | Needs the unresolved prefix not to be http(s) |
| `DDBEDM-17 time-span link without node` | time-span link without node | V1, no step | Core: `sh:or` (`sh:class edm:TimeSpan` / literal / `http(s)` IRI) | `edm:occurredAt` value is a TimeSpan node in the record | yes (pyshacl 0.40.2) | Needs `emitted=None` |
| `DDBEDM-19 dc:relation as text` | dc:relation as text | V1, step 2 | Core: `sh:nodeKind sh:IRI` | `dc:relation` on the CHO is a link | yes (pyshacl 0.40.2) | DCMI allows identifier strings, so warning |
| `DDBEDM-23 building history missing in EDM` | building history missing in EDM | V1, step 1 | Core: `sh:minCount 1` | every `edm:Event` has `edm:hasType` | yes (pyshacl 0.40.2) | Partial: only the untyped half; missing events need the portal view or DenkXweb; fires in all sectors |

## 3. Assumptions about the V1 graph

From [emitters.py](../../scripts/transform/emitters.py) `emit_ddbedm_triples`, `utils.py` and the transform output for real records:

- Non-CHO bare IDs become `urn:ddbedm:<ID>`; every entity with an about gets `rdf:type` of its EDM class; `edm:hasType` sits on the Event; Agent labels are `skos:prefLabel`.
- Link values that name no about stay relative IRIs (`<event/creation>`, `<OH67…>`).
- V1 needs the emitter with `emitted=None`; otherwise Agent, Place, Concept and TimeSpan nodes written for an earlier record are missing.
- One record per data graph is a hard rule for V1: the SPARQL shapes `CORTEX-08 space in URI`, `CORTEX-12 GND http and https` and `CORTEX-22 century offset in time-span` scan the whole graph, so a graph with two records reports both.

## 4. Known limitations

1. Relative IRIs: rdflib cannot load them (in N-Quads `<event/creation> <graph>` is read as one IRI). `validate_records.py` puts `urn:ddbedm-unresolved:` in front of each relative IRI before parsing. `CORTEX-08 space in URI` depends on this prefix, and `DDBEDM-16 location ID without node` and `DDBEDM-17 time-span link without node` need a prefix that is not http(s).
2. `gqsh:` (`https://gemea.ise.fiz-karlsruhe.de/shapes/quality#`) is a provisional namespace.
3. Severity: bug → `sh:Violation`, improvement or heuristic → `sh:Warning`, candidate → `sh:Info`.
4. A result on a property shape names the blank property shape as `sh:sourceShape`; the report writer walks `sh:property` up to the node shape for `defect_id` (as `run_shacl_tests.py` does).
5. `CORTEX-25 internal IDs instead of URIs` gives one result per node, not per record; group the results by `obj_id` before comparing with record counts. It misses a bare-ID link that names no entity in the record, and Organization and Address nodes, which get no `rdf:type`.
6. `DDBEDM-06 hasMet event tokens`: pyshacl reports one result per link, the inventory counts records. A `hasMet` to an existing Agent node is a known false positive.
7. `DDBEDM-10 unlinked Events`: an about-only Event whose `about` has a second part gets an `owl:sameAs` triple, so the `sh:closed` branch flags it despite the exemption.
8. Heuristics are noisy: `CORTEX-13 fused agent label` flags names such as "SpringerLink", "BioMed Central", McCartney or DuMont; `CORTEX-11 identifier holds URL` also flags resolver identifiers (URN, PURL), which need an allow list; `CORTEX-20 repeated value in one literal` flags "New York, New York" and misses repeats joined by `;` with no space.
9. Engines: the back-reference `\1` in `CORTEX-20` is not supported by Rust's regex crate (rudof); Python `\s` matches a no-break space, XPath `\s` does not.
10. Emitter: a value with both a resource and a text keeps only the IRI, so a creator's name is lost on V1 and in MOCHO, which gives `DDBEDM-14 parallel paths` false positives; the `owl:sameAs` objects of a multi-part about are not resolved through the bare-ID index.
11. `CORTEX-22 century offset in time-span` lets the year before the century pass (1699 for the 18th century) and checks the end year only at the century boundary.

## 5. Run the tests

```bash
cd quality/shacl
python3 -m venv .venv && .venv/bin/pip install -r ../../requirements-quality.txt   # once; .venv is git-ignored
.venv/bin/python run_shacl_tests.py
```

- With `pyshacl` installed, every fixture is validated and the reported focus nodes of its row must equal the expected set in `EXPECTED`; all 35 fixture files pass with pyshacl 0.40.2 on rdflib 7.6.0.
- Without `pyshacl`, the script parses all files, checks the shape annotations and runs only the `sh:sparql` shapes; the Core shapes are reported as parse-only.

## 6. Validate every record

This section is how the release reports are made: every record of a JSONL dump, one record per data graph, for graph/ddbedm and graph/mocho.

1. **Data.** `validate_records.py` re-emits each record with the transform of the commit under test (`emitted_entities=None`), so each record graph holds its shared Agent, Place, Concept and TimeSpan nodes. The bulk N-Quads write those nodes only once, with the first record that uses them, so splitting the bulk file would break §3's rules and give false `DDBEDM-16` and `DDBEDM-17` hits. Checked on the Goethe-Faust build: the first record's re-emission equals the bulk file line for line.
2. **Relative IRIs** get the prefix `urn:ddbedm-unresolved:` before parsing (§4 point 1); literals stay unchanged.
3. **Speed.** rdflib re-parses each SPARQL text on every call, which took 88 % of the time; the runner caches the parsed queries by text (fixtures: 359 → 21 ms per graph, same results). The rewritten `CORTEX-08 space in URI` query joins two DISTINCT subqueries (same results on the fixtures and 200 real records, 45 times faster).
4. **Output** in `--outdir`, per graph: `shacl-report-<graph>.ttl.gz` (one `sh:ValidationReport`, N-Triples syntax, valid Turtle; each result also carries `dcterms:identifier` = row ID and `dcterms:source` = DDB item URI) and `shacl-summary-<graph>.csv` (one line per row ID). Status `not applicable` = no record has a focus node of the row's shapes on that graph, `deactivated` = stub shapes (`CORTEX-21`, `CORTEX-24`).
5. **Parallel and resumable.** `index` writes the shard offsets; each `run --part I/N` process takes every N-th shard and writes its parts atomically, so a rerun skips finished shards. Each part is a separate process.

```bash
cd quality/shacl
SRC=<run dir>/transform-src
C=<commit under test>   # the Goethe-Faust reports of graphs v2.0 used transform bd4b265 of the development repository
git -C <gemea clone> archive "$C" scripts/transform config | tar -x -C "$SRC"
A="--jsonl <path to items-all-goethe-faust.json> --transform-src $SRC --outdir <run dir>/run"
.venv/bin/python validate_records.py index $A
for i in 1 2 3 4; do .venv/bin/python validate_records.py run $A --part $i/4 --keep-going & done; wait
.venv/bin/python validate_records.py merge --outdir <run dir>/run --transform-commit "$C" --shapes-commit "$C"
.venv/bin/python -m pytest tests -q   # 22 tests; pytest and langcodes (transform dependency) in .venv
```

