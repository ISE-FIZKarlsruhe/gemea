---
title: "GEMEA: German Memory Atlas"
---
# GEMEA: German Memory Atlas

![GEMEA logo](/public/img/gemea-logo-word.png)

**GEMEA** /ɡəˈmeɪ.jə/ (German Memory Atlas) is an open knowledge graph over approximately 27.5 million digitised objects from the [German Digital Library](https://www.deutsche-digitale-bibliothek.de/) (DDB). The corpus spans seven cultural heritage sectors (archives, libraries, monument preservation, research, media libraries, museums and others) and is aligned to the [MOCHO](https://ise-fizkarlsruhe.github.io/mocho/) mid-level ontology for interoperability.
The alignment is documented in [Aligning DDB Metadata to MOCHO](/05-alignment).

The graph is indexed in [QLever](https://github.com/ad-freiburg/qlever) for high-performance SPARQL querying and published through [SHMARQL](https://github.com/epoz/shmarql) as a dereferenceable Linked Data browser. AI agents can query it directly through [mcp-server-qlever](https://github.com/xorwell/mcp-server-qlever), a Model Context Protocol server.

## Architecture

![The GEMEA data pipeline and its named graphs](/public/img/gemea-resource.svg)

Each pipeline step writes one named graph over the same records, and the provenance of each record is written to `graph/prov`.
The labels above the steps name the defects assessed at each step, and dashed elements cover the Library sector only.
QLever, SHMARQL and the MCP server serve the graph and are not part of the resource.

## Using this site

The menu at the top leads to four tools:

- **Query**: a SPARQL editor that runs queries against the GEMEA endpoint in the browser; results can be downloaded or shared as a link.
- **Browse**: a triple browser. Fill in a subject, predicate or object, or any two of them, and it lists the matching triples. Every IRI in a result table or on an entity page carries three small links, **S**, **P** and **O**: S lists the triples in which that IRI is the subject, P those in which it is the predicate, O those in which it is the object. Clicking from one IRI to the next follows the graph one step at a time without writing SPARQL. For example, [the triples of one photograph from the Deutsche Fotothek](https://gemea.ise.fiz-karlsruhe.de/spo?s=http%3A%2F%2Fwww.deutsche-digitale-bibliothek.de%2Fitem%2F222NZKK63TNRLC2VETRV722VKBDSUVGL). In the **S** column, clicking **O** under `ddb:item/222NZKK63TNRLC2VETRV722VKBDSUVGL` loads the triples in which that item is the object.
- **Entity**: enter a GEMEA URI to open its entity page. The **Table** tab lists the entity's properties with labels; the **Graph** tab draws its neighbourhood, and clicking a node expands it.
- **Story editor**: write data stories (text with live queries, charts and maps) in the [LODEON](https://gitlab.rlp.net/adwmainz/digicademy/lodeon/lodeon-core) editor and publish them on this site; it needs an editor account.

## Statistics

GEMEA v2.0 covers the whole corpus, converted for MOCHO v2.0; the SPARQL endpoint serves it since 17 December 2026.
The figures below are queried live from the endpoint each time this page is opened.
Links to GND Works are being added in a fourth named graph, `graph/work`.

```shmarql
# shmarql-label: Objects in GEMEA

PREFIX edm: <http://www.europeana.eu/schemas/edm/>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

SELECT (xsd:integer(COUNT(?object)) AS ?objects)
WHERE {
  GRAPH <https://gemea.ise.fiz-karlsruhe.de/graph/ddbedm> {
    ?object a edm:ProvidedCHO .
  }
}
```

```shmarql
# shmarql-label: Triples per named graph

PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

SELECT ?graph ?triples
WHERE {
  {
    { SELECT (xsd:integer(COUNT(*)) AS ?triples) WHERE { GRAPH <https://gemea.ise.fiz-karlsruhe.de/graph/ddbedm> { ?s ?p ?o } } }
    BIND("graph/ddbedm" AS ?graph)
    BIND(1 AS ?order)
  }
  UNION
  {
    { SELECT (xsd:integer(COUNT(*)) AS ?triples) WHERE { GRAPH <https://gemea.ise.fiz-karlsruhe.de/graph/mocho> { ?s ?p ?o } } }
    BIND("graph/mocho" AS ?graph)
    BIND(2 AS ?order)
  }
  UNION
  {
    { SELECT (xsd:integer(COUNT(*)) AS ?triples) WHERE { GRAPH <https://gemea.ise.fiz-karlsruhe.de/graph/prov> { ?s ?p ?o } } }
    BIND("graph/prov" AS ?graph)
    BIND(3 AS ?order)
  }
  UNION
  {
    { SELECT (xsd:integer(COUNT(*)) AS ?triples) WHERE { GRAPH <https://gemea.ise.fiz-karlsruhe.de/graph/work> { ?s ?p ?o } } }
    BIND("graph/work" AS ?graph)
    BIND(4 AS ?order)
  }
  UNION
  {
    { SELECT (xsd:integer(COUNT(*)) AS ?nDdbedm) WHERE { GRAPH <https://gemea.ise.fiz-karlsruhe.de/graph/ddbedm> { ?s ?p ?o } } }
    { SELECT (xsd:integer(COUNT(*)) AS ?nMocho) WHERE { GRAPH <https://gemea.ise.fiz-karlsruhe.de/graph/mocho> { ?s ?p ?o } } }
    { SELECT (xsd:integer(COUNT(*)) AS ?nProv) WHERE { GRAPH <https://gemea.ise.fiz-karlsruhe.de/graph/prov> { ?s ?p ?o } } }
    { SELECT (xsd:integer(COUNT(*)) AS ?nWork) WHERE { GRAPH <https://gemea.ise.fiz-karlsruhe.de/graph/work> { ?s ?p ?o } } }
    BIND(?nDdbedm + ?nMocho + ?nProv + ?nWork AS ?triples)
    BIND("total" AS ?graph)
    BIND(5 AS ?order)
  }
}
ORDER BY ?order
```

## Explore

- **[SPARQL endpoint](https://gemea.ise.fiz-karlsruhe.de/sparql)**: query the full corpus.
- **[Download data](https://gemea.ise.fiz-karlsruhe.de/downloads)**: RDF datasets and artefacts from the GEMEA knowledge graph.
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
  url          = {https://gemea.ise.fiz-karlsruhe.de/}
}
```

## Learn more

**Data**: what the DDB records contain

- [Data Source: From the DDB Cortex Export to Parquet](/01-parquet-source)
- [Media Types and Hierarchy Types](/02-mediatype-htype-write-up)
- [Object Types (dc:type)](/03-dc-type-write-up)
- [Languages and Dates Across Sectors](/04-lang-by-year-write-up)

**Model**: how GEMEA represents them

- [Aligning DDB Metadata to MOCHO](/05-alignment)
- [Provenance in GEMEA](/07-provenance)

**Stories**

- [Data Story: How to Become Immortal](/06-german-writers-EN)

**Use**

- [Using this site](#using-this-site)
- [SWIB26 slides](https://doi.org/10.5281/zenodo.24348224)
- [GitHub](https://github.com/ISE-FIZKarlsruhe/gemea)
