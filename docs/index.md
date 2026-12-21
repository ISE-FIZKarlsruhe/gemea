---
title: "GEMEA: German Memory Atlas"
---
# GEMEA: German Memory Atlas

<img src="/public/img/gemea-logo-word.png" alt="GEMEA logo" style="width: 33%; min-width: 180px; height: auto;">

**GEMEA** (German Memory Atlas) is an open knowledge graph over approximately 27.5 million digitised records from the [German Digital Library](https://www.deutsche-digitale-bibliothek.de/) (DDB), aligned to the [MOCHO](https://ise-fizkarlsruhe.github.io/mocho/) ontology.
The menu at the top leads to four tools: **Entity**, **Browse**, **Query** and the **Story editor**.
How GEMEA is built, its statistics and how to cite it are in [About GEMEA](/about).

## Featured Entity

![Preview of the Graph tab for a volume of Goethe's collected works linked to the GND Work Faust, part 2](/images/screenshot-graph-featured.png)

*Preview of a feature in development: the Graph tab of the entity page of volume 12 of "Goethe's sämmtliche Werke" (1840), which holds Faust, part 2, linked to the GND Work "Faust. Eine Tragödie, zweiter Teil"; stars mark the performances of the Work.*

Example: [the triples of this record](https://gemea.ise.fiz-karlsruhe.de/spo?s=https%3A%2F%2Fgemea.ise.fiz-karlsruhe.de%2Fmocho%2FNEL6FUWBOR4IGNBIWEITW63XM7TWO46L).

## Explore an Entity

In **Entity**, enter a GEMEA URI to open its entity page.
The **Table** tab lists the entity's properties with labels; the **Graph** tab draws its neighbourhood, and clicking a node expands it.

![The Graph tab of the entity page for Faust: Eine Tragödie, with Goethe expanded](/images/screenshot-graph-goethe-faust.png)

*Graph: the entity page of one "Faust: Eine Tragödie" record, with its creator, Johann Wolfgang von Goethe, expanded; the legend gives the node types.*

## Browse the Triples

**Browse** is a triple browser. Fill in a subject, predicate or object, or any two of them, and it lists the matching triples.
Every IRI in a result table or on an entity page carries three small links, **S**, **P** and **O**: S lists the triples in which that IRI is the subject, P those in which it is the predicate, O those in which it is the object.
Clicking from one IRI to the next follows the graph one step at a time without writing SPARQL.
For example, [the triples of one photograph from the Deutsche Fotothek](https://gemea.ise.fiz-karlsruhe.de/spo?s=http%3A%2F%2Fwww.deutsche-digitale-bibliothek.de%2Fitem%2F222NZKK63TNRLC2VETRV722VKBDSUVGL). In the **S** column, clicking **O** under `ddb:item/222NZKK63TNRLC2VETRV722VKBDSUVGL` loads the triples in which that item is the object.

## Query the Graph

**Query** is a SPARQL editor that runs queries against the GEMEA endpoint in the browser; results can be downloaded or shared as a link.
[Example queries](https://github.com/ISE-FIZKarlsruhe/gemea/tree/main/queries), SPARQL and SQL, are on GitHub.

<img src="/images/screenshot-query.png" alt="The Query editor with a SPARQL query for the objects created by Goethe and their titles" width="360">

*Query: the objects whose creator is Johann Wolfgang von Goethe (GND 118540238), with their titles.*

## Read and Write Data Stories

The **Story editor** is for writing data stories (text with live queries, charts and maps) in the [LODEON](https://gitlab.rlp.net/adwmainz/digicademy/lodeon/lodeon-core) editor and publishing them on this site; it needs an editor account.
The first data story is [📖 How to Become Immortal](/data-story/how-to-become-immortal).

## Access and Download

- **[SPARQL endpoint](https://gemea.ise.fiz-karlsruhe.de/sparql)**: query the full corpus.
- **[Download data](https://gemea.ise.fiz-karlsruhe.de/downloads/gemea/)**: RDF datasets and artefacts from the GEMEA knowledge graph.
- **Checksums**: a SHA-256 checksum file for each release is published with the release, next to the dumps; patches added after a release carry their own `.sha256` file.
- **[Goethe-Faust corpus](https://gemea.ise.fiz-karlsruhe.de/downloads/goethe-faust/)**: JSON and N-Quads.
- **[GitHub](https://github.com/ISE-FIZKarlsruhe/gemea)**: source code of the GEMEA knowledge graph.
- **Licences**: data under [CC BY 4.0](https://github.com/ISE-FIZKarlsruhe/gemea/blob/main/LICENSE-DATA), code under [MIT](https://github.com/ISE-FIZKarlsruhe/gemea/blob/main/LICENSE).

## Learn More

- [About GEMEA](/about): architecture, statistics, citation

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
