---
title: "GEMEA: German Memory Atlas"
---
# GEMEA: German Memory Atlas

**GEMEA** (German Memory Atlas) is an open knowledge graph over approximately 27.5 million digitised objects from the [German Digital Library](https://www.deutsche-digitale-bibliothek.de/) (DDB). The corpus spans seven cultural heritage sectors — archives, libraries, museums, media libraries, research institutions, monument preservation offices, and others — and is aligned to the [MOCHO](https://github.com/ISE-FIZKarlsruhe/mocho) mid-level ontology for interoperability.
The alignment is documented in [Aligning DDB Metadata to MOCHO](/05-alignment).

The graph is indexed in [QLever](https://github.com/ad-freiburg/qlever) for high-performance SPARQL querying and published through [SHMARQL](https://github.com/epoz/shmarql) as a dereferenceable Linked Data browser. AI agents can query it directly via the [mcp-server-qlever](https://github.com/xorwell/mcp-server-qlever) using the Model Context Protocol.

## Statistics

| Metric | Value |
| ------ | ----- |
| Digitised objects | 27,526,560 |
| Triples | 3,149,985,845 |
| Named graphs | 4 |
| Cultural heritage sectors | 7 |

Release graphs v2.0 covers the Goethe-Faust corpus (115,432 records) converted for MOCHO v2.0.

## Explore

- **[Explore (SHMARQL)](https://gemea.ise.fiz-karlsruhe.de/shmarql/)** — the dereferenceable Linked Data browser for the GEMEA knowledge graph.
- **[SPARQL endpoint](https://gemea.ise.fiz-karlsruhe.de/sparql)** — query the full corpus.
- **[Download data](https://gemea.ise.fiz-karlsruhe.de/downloads)** — RDF datasets and artefacts from the GEMEA knowledge graph.
- **[Goethe-Faust corpus](https://gemea.ise.fiz-karlsruhe.de/downloads/goethe-faust/)** — JSON and N-Quads.
- **[Graphs v2.0](https://github.com/ISE-FIZKarlsruhe/gemea/tree/main/releases/graphs-v2.0)** — checksums, manifest, VoID/DCAT, object IDs and SHACL summaries.
- **[Example queries](https://github.com/ISE-FIZKarlsruhe/gemea/tree/main/queries)** — SPARQL and SQL.
- **[GitHub](https://github.com/ise-fizkarlsruhe/gemea)** — source code of the GEMEA knowledge graph.

## Citation

Please cite the resource paper:

```bibtex
@misc{tan2027gemea,
  author       = {Tan, Mary Ann and Posthumus, Etienne and Gesese, Genet Asefa and Sack, Harald},
  year         = {2027},
  title        = {{GEMEA: An Open Knowledge Graph Infrastructure for German Cultural Heritage Metadata}},
  note         = {Submitted to the Resources Track of the 24th Extended Semantic Web Conference (ESWC 2027), Limassol, Cyprus, under review}
}
```

The first presentation of GEMEA:

```bibtex
@misc{tan2026swib,
  author       = {Tan, Mary Ann},
  year         = {2026},
  month        = nov,
  title        = {{GEMEA: Germany's Cultural Memory as a Linked Knowledge Graph}},
  howpublished = {{Presentation at SWIB26: Semantic Web in Libraries, online, 18 November 2026}},
  url          = {https://gemea.ise.fiz-karlsruhe.de/}
}
```

## Learn more

- [Data Source: From the DDB API to Parquet](/01-parquet-source)
- [Media Types and Hierarchy Types](/02-mediatype-htype-write-up)
- [Object Types (dc:type)](/03-dc-type-write-up)
- [Languages and Dates Across Sectors](/04-lang-by-year-write-up)
- [Aligning DDB Metadata to MOCHO](/05-alignment)
- [Data Story: How to Become Immortal](/06-german-writers-EN)
- [SWIB26 slides](https://doi.org/10.5281/zenodo.24348224)
- [GitHub](https://github.com/ise-fizkarlsruhe/gemea)
