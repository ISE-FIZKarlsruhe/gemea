# GEMEA graphs v2.0: Goethe-Faust reference build

The reference build of the GEMEA transform for MOCHO v2.0 (term namespace `https://w3id.org/mocho#`) on the Goethe-Faust corpus of the Deutsche Digitale Bibliothek (DDB), 115,432 records: small enough to download, check and rebuild.
GEMEA v2.0 itself covers the whole DDB corpus (about 27.5 million objects) and is described in the repository README; the same transform built both: development commit `859b083`, the transform of public release v2026.12.17.
Release date: 2026-12-17; files built on 2026-12-18.

## 1. Files

| **File** | **In Git** | **Content** |
|---|---|---|
| `gemea-ddbedm.nq.gz` | no | `graph/ddbedm`: the DDB-EDM records as delivered by DDB (passthrough), 6,482,545 quads |
| `gemea-mocho.nq.gz` | no | `graph/mocho`: the records mapped to MOCHO v2.0, 3,829,878 quads |
| `gemea-prov.nq.gz` | no | `graph/prov`: record-level provenance (PROV-O), 1,370,838 quads |
| `gemea-ids.txt.gz` | yes | the DDB object IDs of the 115,432 records, one per line, sorted; enough to fetch the same record set again from the DDB API |
| `SHA256SUMS` | yes | SHA-256 of the three N-Quads files, the ID list and the two SHACL reports |
| `MANIFEST.json` | yes | transform commit, input checksum, MOCHO version with its ontology IRI and version IRI, release date, quads per graph, number of object IDs, file sizes and checksums |
| `void.ttl` | yes | VoID and DCAT description: the release as `void:Dataset` and `dcat:Dataset` (licence, source, `dcterms:conformsTo` the MOCHO version IRI, triples per graph), one `dcat:Distribution` per file with media type, byte size, SHA-256 and download URL |
| `run-stats.json` | yes | the transform's run statistics, with file paths reduced to file names |
| `ddb-quality-shapes.shacl.ttl` | yes | SHACL shapes, release 2.0, one per quality-inventory row (`CORTEX-NN` values, `DDBEDM-NN` connections) |
| `shacl-report-ddbedm.ttl.gz`, `shacl-report-mocho.ttl.gz` | no | one `sh:ValidationReport` per graph, in N-Triples syntax (valid Turtle); each result carries `dcterms:identifier` = the inventory row ID and `dcterms:source` = the DDB item URI |
| `shacl-summary-ddbedm.csv`, `shacl-summary-mocho.csv` | yes | one line per inventory row ID: status (checked, not applicable, deactivated), records checked, targeted and with a result, results by severity, the transform and shapes commits |

Quad counts are from `MANIFEST.json`. The graph IRIs are `https://gemea.ise.fiz-karlsruhe.de/graph/{ddbedm,mocho,prov}`.

The N-Quads files (112.5 MB, 77.6 MB and 23.8 MB gzipped) are not in Git: GitHub refuses files over 100 MB and every rebuild would add about 200 MB to the history. `SHA256SUMS` and `MANIFEST.json` pin the exact files; they are distributed separately (see §5). The two SHACL reports (73.9 MB gzipped for `graph/ddbedm`, 32 kB for `graph/mocho`) are handled the same way.

## 2. How the files were built

- **Transform:** development commit `859b083`, the transform of public release v2026.12.17 (`scripts/transform/`), run on 2026-12-18: 115,432 records in 2 min 18 s, 0 errors:

```bash
cd scripts
python -m transform --jsonl items-all-goethe-faust.json --stem items-all-goethe-faust --outdir $RUN \
    --pt-cho-links physicalthing_cho_links_20261215.csv --agent-links agent_link_table_20261215_mac.duckdb \
    --agent-uris agent_labels.duckdb --stats full
```

- **Input:** the Goethe-Faust record dump `items-all-goethe-faust.json`, SHA-256 `01fad825a0fb365d67daf6deebfa57e39f1491b2443abc011921d5a0b074771e`.
- **Lookup inputs:** the same kinds as the full v2.0 run (`releases/graphs-v2.0/README.md` §3.2); not yet in the download folder.

| **File** | **SHA-256** | **Content** |
|---|---|---|
| `agent_link_table_20261215_mac.duckdb` | `b6fae37a2770594e66baac68c80c702757e106648d968b398ef1a4732a4ea4a8` | agent link table (`--agent-links`), the same file as in the full v2.0 run |
| `physicalthing_cho_links_20261215.csv` | `b5e39741d2c55542e1cfe59705a2af3625450af8188e82f3c9c0322671716fc7` | PhysicalThing → CHO links of the Goethe-Faust records (`--pt-cho-links`) |
| `agent_labels.duckdb` | `6bdc92845c0762e11dfafb998bbc2670fef4bb121aeec808fe0540b825f42232` | corpus agent set (`--agent-uris`), from the prescan of the same DDB dump as the full v2.0 run (2026-05-06); not the byte-identical copy the full run wrote |
- **Release files:** `scripts/py/build_graphs_release.py` streams the run's N-Quads once into one gzipped file per graph and writes `SHA256SUMS`, `MANIFEST.json`, `run-stats.json` and `void.ttl`; `--ids` writes the ID list from the transform input after checking its SHA-256 and record count; `--extra` adds the two SHACL reports to the checksums:

```bash
RUN=<transform output folder>
.venv/bin/python scripts/py/build_graphs_release.py \
    --nq $RUN/items-all-goethe-faust.nq --stats $RUN/items-all-goethe-faust-stats.json \
    --commit 859b083 --input-sha256 01fad825a0fb365d67daf6deebfa57e39f1491b2443abc011921d5a0b074771e \
    --outdir releases/graphs-v2.0-goethe-faust --mocho-version 2.0 --release-date 2026-12-17 \
    --title "GeMeA graphs v2.0 (Goethe-Faust corpus, MOCHO v2.0)" \
    --download-base https://gemea.ise.fiz-karlsruhe.de/downloads/goethe-faust/ \
    --ids items-all-goethe-faust.json \
    --extra shacl-report-ddbedm.ttl.gz --extra shacl-report-mocho.ttl.gz
```

## 3. How the quality reports were made

- **Validator:** pyshacl 0.40.2 with rdflib 7.6.0, `advanced=True`, no inference; runner `validate_records.py`, next to the shapes in `quality/shacl/` (with the fixtures and tests), shapes at commit `f0c73c2`. All 115,432 records were validated in 8 parts (about 34 min), none failed: 854,921 results on `graph/ddbedm`, 108 on `graph/mocho`.
- **Per record, not from the bulk files:** the bulk N-Quads write each shared Agent, Place, Concept and TimeSpan only once, with the first record that uses it, so splitting them would not give every record its own description. Each record is therefore re-emitted with the transform at `859b083` (shared entities written in every record) and validated alone, `graph/ddbedm` and `graph/mocho` separately.
- **Re-emitted without the lookup inputs:** the validator calls the transform without the agent link table, the PhysicalThing links, the agent role lookup and the corpus agent set of §2. `graph/ddbedm` does not depend on them; the validated `graph/mocho` lacks the agent links, agent roles and PhysicalThing → CHO IRIs that `gemea-mocho.nq.gz` carries, so the `graph/mocho` report checks a reduced form of it.
- **Relative IRIs** in the source get the prefix `urn:ddbedm-unresolved:`, because rdflib cannot parse them in N-Quads.
- **`graph/mocho`:** most shapes target DDB-EDM terms, so the summary marks them "not applicable" there rather than reporting 0.

## 4. What changed for MOCHO v2.0

Compared with the previous transform output of the same corpus:

- MOCHO terms use the w3id namespace `https://w3id.org/mocho#`.
- No VRA Core and no DoCO classes; the retired classes `mocho:ImageManifestation`, `mocho:ImageWork` and `mocho:ImmovableWork` are gone; records without a better class are `mocho:Manifestation`.
- Records without a digital representation are typed in `graph/mocho` too.
- A record's media types are all written; the class follows a fixed precedence (text before image).
- Agents: an agent IRI is linked with `dcterms:contributor`, `dcterms:publisher` or `mocho:hasCreator`; a name given without an IRI stays a literal on `dc:creator`, `dc:contributor` or `dc:publisher`.
- GND IRIs in `graph/mocho` always use `https://d-nb.info/gnd/`; `graph/ddbedm` keeps the form DDB delivered.
- The data provider's ISIL is `wdt:P791` (Wikidata "ISIL") with the code as a literal, and `owl:sameAs` to its ZDB organisation record.

## 5. Getting and checking the files

The N-Quads files and the SHACL reports are served at <https://gemea.ise.fiz-karlsruhe.de/downloads/goethe-faust/>, next to the input `items-all-goethe-faust.json`. After downloading them into this folder:

```bash
shasum -a 256 -c SHA256SUMS     # or: sha256sum -c SHA256SUMS
```

To rebuild them instead, run the transform at development commit `859b083` (the transform of public release v2026.12.17) on the same input with the lookup inputs of §2, and then the release command in §2. The rebuilt files hold the same quads, but the transform does not yet write them in a fixed order, so compare the sorted quads (e.g. `gzip -dc gemea-mocho.nq.gz | LC_ALL=C sort | shasum -a 256`), not the file checksums. The gzip files themselves carry no timestamp, so the same quads in the same order give the same checksum.

## 6. License

- **This release:** CC BY 4.0 (`LICENSE-DATA` at the repository root).
- **Source metadata:** the DDB metadata is under CC0 ("die Metadaten stehen unter einer CC0–Lizenz", <https://www.deutsche-digitale-bibliothek.de/content/lizenzen>), so it can be republished under CC BY 4.0.
- **Digital objects:** the release contains no media files, only links to them. The rights to each digital object stay with its data provider. Rights are kept as the providers declare them, on the aggregation and on each web resource: `edm:rights` contains the EDM rights statement and `dcterms:rights` a rights statement from the DDB vocabulary, chosen by the provider. "Für die Rechteangaben gelten die jeweils verlinkten Bedingungen" (same page). The statements include the Public Domain Mark, In Copyright and Creative Commons licences, among others.
- **AI training:** the DDB states that objects whose metadata carry a VG Bild-Kunst notice may not be used to train AI outside the statutory exceptions (<https://www.deutsche-digitale-bibliothek.de/content/nutzungshinweise>). This also applies when the data is used through the MCP interface.
