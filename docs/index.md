---
title: "GEMEA: German Memory Atlas"
---
# GEMEA: German Memory Atlas

<img src="/public/img/gemea-logo-word.png" alt="GEMEA logo" style="width: 33%; min-width: 180px; height: auto;">

**GEMEA** /dʒəˈmeɪ.jə/ (German Memory Atlas) is an open knowledge graph over approximately 27.5 million digitised records from the [German Digital Library](https://www.deutsche-digitale-bibliothek.de/) (DDB). The corpus spans seven cultural heritage sectors (archives, libraries, monument preservation, research, media libraries, museums and others) and is aligned to the [MOCHO](https://ise-fizkarlsruhe.github.io/mocho/) Middle Ontology for Cultural Heritage Objects for interoperability.
The name is written both GEMEA and GeMeA; the two spellings are used interchangeably.
The alignment is documented in [DDB-EDM to MOCHO Alignment](/05-alignment).

The graph is indexed in [QLever](https://github.com/ad-freiburg/qlever) for high-performance SPARQL querying and published through [SHMARQL](https://github.com/epoz/shmarql) as a dereferenceable Linked Data browser. AI agents can query it directly through [mcp-server-qlever](https://github.com/xorwell/mcp-server-qlever), a Model Context Protocol server.

## From an Aggregated View to Aggregated Data

Bringing together the collections of hundreds of archives, libraries, museums and media libraries, each with its own metadata format and cataloguing tradition, is a demanding task.
The DDB meets it with DDB-EDM[^ruehle2014], its extension of the [Europeana Data Model (EDM)](https://www.europeana.eu/): records from very different institutions are shown in the same way, and the portal offers a metadata search with faceted filtering across all of them.
A shared view is a first level of aggregation.
The records themselves carry more than the view needs, such as values on unexpected properties, punctuation included, that encode cataloguing conventions, and the difference between a work like Goethe's *Faust* and its editions and performances.
GEMEA asks how this information can be kept when the records are aggregated as data.

GEMEA migrates the records alongside their source rather than replacing it.
Its pipeline runs in three steps, and each step writes its own named graph over the same records: the DDB-EDM records, with malformed IRIs encoded and internal IDs replaced by `urn:` identifiers, their alignment to MOCHO, and their links to Works in the German Integrated Authority File (GND).
Because every step keeps the same records, the quality of the metadata can be assessed before and after each step, and each defect traced to the step where it appears.
The defects found in the DDB's cortex records, the form in which the DDB stores each object after mapping it (see [Heterogeneous Metadata](/00-heterogeneous-metadata)), are collected in [an inventory](/08-quality-inventory) that can inform the DDB.

GEMEA is released in versions and can be queried through a SPARQL endpoint, explored in a Linked Data browser, or used by AI agents through the Model Context Protocol.

## Architecture

![The GEMEA data pipeline and its named graphs](/public/img/gemea-resource.svg)

Each pipeline step writes one named graph over the same records, and the provenance of each record is written to `graph/prov`.
The labels above the steps name the kind of defect assessed at each step, and dashed elements show pipeline step 3.
QLever, SHMARQL and the MCP server serve the graph and are not part of the resource.

## Using this site

The menu at the top leads to four tools:

- **Query**: a SPARQL editor that runs queries against the GEMEA endpoint in the browser; results can be downloaded or shared as a link.

    <img src="/images/screenshot-query.png" alt="The Query editor with a SPARQL query for the objects created by Goethe and their titles" width="480">

    *Query: the objects whose creator is Johann Wolfgang von Goethe (GND 118540238), with their titles.*

- **Browse**: a triple browser. Fill in a subject, predicate or object, or any two of them, and it lists the matching triples. Every IRI in a result table or on an entity page carries three small links, **S**, **P** and **O**: S lists the triples in which that IRI is the subject, P those in which it is the predicate, O those in which it is the object. Clicking from one IRI to the next follows the graph one step at a time without writing SPARQL. For example, [the triples of one photograph from the Deutsche Fotothek](https://gemea.ise.fiz-karlsruhe.de/spo?s=http%3A%2F%2Fwww.deutsche-digitale-bibliothek.de%2Fitem%2F222NZKK63TNRLC2VETRV722VKBDSUVGL). In the **S** column, clicking **O** under `ddb:item/222NZKK63TNRLC2VETRV722VKBDSUVGL` loads the triples in which that item is the object.
- **Entity**: enter a GEMEA URI to open its entity page. The **Table** tab lists the entity's properties with labels; the **Graph** tab draws its neighbourhood, and clicking a node expands it.

    ![The Graph tab of the entity page for Faust: Eine Tragödie, with Goethe expanded](/images/screenshot-graph-goethe-faust.png)

    *Graph: the entity page of one "Faust: Eine Tragödie" record, with its creator, Johann Wolfgang von Goethe, expanded; the legend gives the node types.*

- **Story editor**: write data stories (text with live queries, charts and maps) in the [LODEON](https://gitlab.rlp.net/adwmainz/digicademy/lodeon/lodeon-core) editor and publish them on this site; it needs an editor account.

## Statistics

GEMEA v2.0 covers the whole corpus, converted for MOCHO v2.0, and is served by the SPARQL endpoint.
The object count below is queried live from the endpoint each time this page is opened.
Links to GND Works are kept in a fourth named graph, `graph/work`.

### Objects in GEMEA

<style>table.sparql-results th.rownum, table.sparql-results td.rownum { display: none; }</style>

```shmarql
PREFIX edm: <http://www.europeana.eu/schemas/edm/>

SELECT ?objects
WHERE {
  {
    SELECT (STR(COUNT(?object)) AS ?n)
    WHERE {
      GRAPH <https://gemea.ise.fiz-karlsruhe.de/graph/ddbedm> {
        ?object a edm:ProvidedCHO .
      }
    }
  }
  BIND(STRLEN(?n) AS ?len)
  BIND(IF(?len > 6,
          CONCAT(SUBSTR(?n, 1, ?len - 6), ",", SUBSTR(?n, ?len - 5, 3), ",", SUBSTR(?n, ?len - 2, 3)),
          IF(?len > 3,
             CONCAT(SUBSTR(?n, 1, ?len - 3), ",", SUBSTR(?n, ?len - 2, 3)),
             ?n)) AS ?objects)
}
```

### Triples in GEMEA

Triples per named graph: written by the v2.0 transform and its patches, and served by the endpoint.

| Named graph | Written | Served |
| ----------- | ------: | -----: |
| `graph/ddbedm` | 1,209,962,264 | 1,120,028,312 |
| `graph/mocho` | 757,858,592 + 561,911 | 644,103,454 |
| `graph/prov` | 286,399,031 + 161 | 267,750,082 |
| `graph/work` | 200,732 | 200,732 |
| other graphs | | 40,492 |
| **Total**, including the patches and `graph/work` | **2,254,982,691** | **2,032,122,833** |

`graph/prov` includes 50,531,502 triples of provenance shared across sectors.
After the transform, two patches were loaded: 561,911 `mocho:hasCreator` links in `graph/mocho`, and the GND Work links in `graph/work` with 161 triples of their provenance in `graph/prov`; both are downloadable with checksums.
`graph/work` holds the GND Work links of the current linking run, with the linked Works and, for playbills, the dated performances.
The run graphs `graph/work/<run>/rule-span` and `…/model-span` repeat the links of `graph/work`, split by how the title span was found (rules or the Flair NER model); they hold 206,063 triples together and are not added to the total.
The served counts per graph overlap by 239 triples, so the column adds up to slightly more than the distinct total.
The endpoint serves fewer triples than were written: the N-Quads files hold every line the transform wrote, including duplicates, and the endpoint counts each distinct triple once.

## Explore

- **[SPARQL endpoint](https://gemea.ise.fiz-karlsruhe.de/sparql)**: query the full corpus.
- **[Download data](https://gemea.ise.fiz-karlsruhe.de/downloads/gemea/)**: RDF datasets and artefacts from the GEMEA knowledge graph.
- **Checksums**: a SHA-256 checksum file for each release is published with the release, next to the dumps; patches added after a release carry their own `.sha256` file.
- **[Goethe-Faust corpus](https://gemea.ise.fiz-karlsruhe.de/downloads/goethe-faust/)**: JSON and N-Quads.
- **[Example queries](https://github.com/ISE-FIZKarlsruhe/gemea/tree/main/queries)**: SPARQL and SQL.
- **[GitHub](https://github.com/ISE-FIZKarlsruhe/gemea)**: source code of the GEMEA knowledge graph.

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
  doi          = {10.5281/zenodo.24348224},
  url          = {https://zenodo.org/records/24348224}
}
```

## Learn more

**Data**: what the DDB records contain

- [Heterogeneous Metadata](/00-heterogeneous-metadata)
- [DDB-EDM](/ddb-edm/)
  - [Types in DDB-EDM](/ddb-edm/types)
  - [Title Length in DDB Library Records](/ddb-edm/title-length)
  - [Languages and Dates Across Sectors](/ddb-edm/languages-and-dates)

**Model and quality**: how GEMEA represents them

- [DDB-EDM to MOCHO Alignment](/05-alignment)
- [Metadata Quality](/03-metadata-quality), with the [Defect Inventory](/08-quality-inventory)
- [Competency Questions](/07-competency-questions)
- [Provenance](/provenance)

**Data Story**

- [📖 How to Become Immortal](/data-story/how-to-become-immortal)

**Use**

- [Using this site](#using-this-site)
- [SWIB26 slides](https://zenodo.org/records/24348224)
- [GitHub](https://github.com/ISE-FIZKarlsruhe/gemea)

## Acknowledgement

Many thanks to Daniel van Ross, who set up the bulk downloads from which the DDB SQLite files were prepared.

[^ruehle2014]: Rühle, S., Schulze, F., Büchner, M.: Applying a linked data compliant model: The usage of the Europeana Data Model by the Deutsche Digitale Bibliothek. In: Proceedings of the International Conference on Dublin Core and Metadata Applications. Dublin Core Conference, Dublin Core Metadata Initiative, Dublin, OH, USA (2014). [https://doi.org/10.23106/dcmi.952136503](https://doi.org/10.23106/dcmi.952136503)
