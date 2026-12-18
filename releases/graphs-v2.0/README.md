# GEMEA graphs v2.0: full corpus

GEMEA v2.0 maps the whole corpus of the Deutsche Digitale Bibliothek (DDB) to MOCHO v2.0 (term namespace `https://w3id.org/mocho#`).
The files are too large for Git; they are served from the download folder `https://gemea.ise.fiz-karlsruhe.de/downloads/gemea/`, and this folder pins them by checksum.
Sizes and counts are on the GEMEA landing page.
For a build small enough to download, check and rebuild, see the Goethe-Faust reference build in [`../graphs-v2.0-goethe-faust/`](../graphs-v2.0-goethe-faust/).
Release date: 2026-12-17.

## 1. Files

| **File** | **Content** |
|---|---|
| `SHA256SUMS` | SHA-256 of every file in `nq/`, `stats/`, `logs/`, `duckdb/`, `parquet/` and `patches/` of the download folder, paths relative to it |
| `void.ttl` | VoID and DCAT description: the release as `void:Dataset` and `dcat:Dataset` with the triples served per graph after both patches, the SPARQL endpoint, and one `dcat:Distribution` per RDF dump and patch file with its download URL and SHA-256 |

Check a download from the download folder's root with `sha256sum --check --ignore-missing SHA256SUMS`.

## 2. How the files were built

- **Transform:** gemea commit `859b083` (`scripts/transform/`), MOCHO v2.0.
- **Creator patch:** for every `dcterms:creator` IRI in `graph/mocho`, `patches/mocho-hascreator-20261217.nq` adds `mocho:hasCreator` with the same IRI, leaving out lines already there. Built from the v2.0 N-Quads and loaded into the live endpoint on 2026-12-17.
- **GND Werk links:** `graph/work` is not part of the v2.0 dump; `patches/gnd-work-links-20261217.nq` holds the links and `patches/gnd-work-links-prov-20261217.nq` the provenance of the linking run.
- Each patch file has its own `.sha256` next to it.

## 3. Input

The input is the DDB dump as one SQLite file per sector (`s1.sqlite` to `s7.sqlite`), plus four files the build reads next to it (§3.2).
These checksums were computed after the build; the files were unmodified since before it started (every modification time is before the run start, 2026-12-16 16:55:48 UTC).

### 3.1 DDB dump

| **File** | **SHA-256** | **Last modified (UTC)** |
|---|---|---|
| `s1.sqlite` | `660008433c70e9f763907997c49d4ae2c1242697810987ad8ba90ddba5355468` | 2026-05-06 16:00:51 |
| `s2.sqlite` | `e2d2570f9e749780f13ed024f720e7ecb9afa5fb59d2ab93145833ef5aa12323` | 2026-05-06 15:33:47 |
| `s3.sqlite` | `0486791b24d4c7c3c6193f32cb62435dce16d83d447b2e0e456fc9e5bd24d304` | 2026-05-06 15:35:49 |
| `s4.sqlite` | `7856c0227ff117bef0b8379a2cbb763656d91cd86c9e40074a3c5b5621f4ff74` | 2026-05-06 15:36:45 |
| `s5.sqlite` | `4ff2f8429f67e0b51ca3e2f5e9031b40ff27d64c2f7d9b373ee0adcaea1822fc` | 2026-05-06 15:40:22 |
| `s6.sqlite` | `10c8143605c4ce2108a56cd0c0e05496dc92fa950361209fe67028a40340a74e` | 2026-05-06 15:43:37 |
| `s7.sqlite` | `ce73590d6d02ee0b856ab3dd2fc5ba84b0455e32e759c884f115198bd4b6f87d` | 2026-05-06 15:46:49 |

### 3.2 Other inputs

All four were last modified on 2026-12-16 between 16:48:34 and 16:48:39 UTC, before the run start.

| **File** | **SHA-256** | **Content** |
|---|---|---|
| `agent_link_table_20261215_mac.duckdb` | `b6fae37a2770594e66baac68c80c702757e106648d968b398ef1a4732a4ea4a8` | agent link table (`--agent-links`): a creator or contributor name without a URI whose label has exactly one target takes that IRI in `graph/mocho` |
| `physicalthing_cho_links_20261215.csv` | `d06afa29e4865f03e0c50a4361f84a40e246229b12df1799f1f027e66f702a1e` | PhysicalThing → CHO link table (`--pt-cho-links`): a linked PhysicalThing takes its CHO IRI in `graph/mocho` |
| `ontology-ddbedm-1.0.nq` | `42e8fcdceeba87a52741ccddcbc9ead96ef6a8bed1477ab2a128cb4004fd3ef4` | the DDB-EDM ontology graph, loaded next to the data; also in `nq/ontology/` of the download folder |
| `ontology-mocho-2.0.nq` | `113028a1d981a6f8b27087749406186a4b0dcebfc9e591c46acf2fb0cc793ae0` | the MOCHO v2.0 ontology graph, loaded next to the data; also in `nq/ontology/` of the download folder |
