---
title: "Provenance in GEMEA"
---
# Provenance in GEMEA

Every triple in GEMEA comes from somewhere: a provider's record, DDB's mapping of that record, or a linking run that GEMEA added.
Provenance in GEMEA answers three questions:

1. **Where does a record come from?** Which institution delivered it, in which dataset, and which DDB mapping turned it into DDB-EDM.
2. **When was it produced?** The DDB ingest time and the record's DDB revision.
3. **How was a GND Work link made?** Which method found the title, which software linked it, with which settings and against which GND snapshot.

All provenance is written in [PROV-O](https://www.w3.org/TR/prov-o/) to the named graph `https://gemea.ise.fiz-karlsruhe.de/graph/prov`.
The GND links themselves are described with PROV-CRED ([Tan et al., 2026](https://ceur-ws.org/Vol-4293/paper67.pdf)), an extension of PROV-O for enrichment activities.

## 1. Provenance per pipeline step

![The GEMEA data pipeline and its named graphs](https://raw.githubusercontent.com/ISE-FIZKarlsruhe/gemea/main/docs/images/gemea-resource.svg)

| Pipeline step | Output | Provenance recorded |
| --- | --- | --- |
| 1. cortex → DDB-EDM (DDB's XSLT mapping) | `graph/ddbedm` | Per record: dataset, mapping version, ingest time, revision, provider (§2) |
| 2. DDB-EDM → MOCHO (GEMEA transform) | `graph/mocho` | The MOCHO object is linked to its DDB-EDM record by `owl:sameAs`; no run provenance yet (§4) |
| 3. → GND (Work linking) | `graph/work` | Per run: one activity per method, the software and model used, settings, inputs and the graph each run wrote (§3) |

## 2. Record provenance

Each DDB record carries the metadata of its own delivery.
GEMEA keeps it in five kinds of nodes, without a separate activity per record: a per-record activity would add one node per record and no information the ingest time does not already give.

```
CHO ──prov:wasDerivedFrom──► Dataset ──prov:wasAttributedTo──► Provider
    ──prov:wasAttributedTo─► XSLT mapping ──prov:actedOnBehalfOf──► DDB
    ──prov:generatedAtTime─► ingest time
    ──dcterms:hasVersion───► DDB revision
```

| Node | Type | URI pattern |
| --- | --- | --- |
| CHO | `prov:Entity` | `http://www.deutsche-digitale-bibliothek.de/item/<item-id>` |
| Dataset | `dcat:Dataset`, `prov:Entity` | `urn:ddbedm:dataset:<dataset-id>` |
| XSLT mapping | `prov:SoftwareAgent` | `urn:ddbedm:xslt:<mapping-version>` |
| Provider | `prov:Agent`, `foaf:Organization` | `urn:ddbedm:provider:<provider-id>` |
| DDB | `prov:Agent`, `foaf:Organization` | `http://www.deutsche-digitale-bibliothek.de` |

Dataset, mapping, provider and DDB are shared by many records and described once.
The source record that DDB keeps for each item (`https://api.deutsche-digitale-bibliothek.de/2/items/<item-id>/source/record`) is a `prov:Entity` with the rights statement and the location of its digital copy.

A photograph from the Deutsche Fotothek, as written to `graph/prov`:

```turtle
@prefix prov:     <http://www.w3.org/ns/prov#> .
@prefix dcat:     <http://www.w3.org/ns/dcat#> .
@prefix dcterms:  <http://purl.org/dc/terms/> .
@prefix foaf:     <http://xmlns.com/foaf/0.1/> .
@prefix owl:      <http://www.w3.org/2002/07/owl#> .
@prefix rdfs:     <http://www.w3.org/2000/01/rdf-schema#> .
@prefix schema:   <https://schema.org/> .
@prefix wdt:      <http://www.wikidata.org/prop/direct/> .
@prefix xsd:      <http://www.w3.org/2001/XMLSchema#> .
@prefix ddb-item: <http://www.deutsche-digitale-bibliothek.de/item/> .

ddb-item:222NZKK63TNRLC2VETRV722VKBDSUVGL
    a prov:Entity ;
    prov:wasDerivedFrom  <urn:ddbedm:dataset:76409877634279609sQOu> ;
    prov:wasAttributedTo <urn:ddbedm:xslt:6.18> ;
    prov:generatedAtTime "2026-01-07T15:40:43+0100"^^xsd:dateTime ;
    dcterms:hasVersion   "43" ;
    dcterms:references   ddb-item:222NZKK63TNRLC2VETRV722VKBDSUVGL .

<urn:ddbedm:dataset:76409877634279609sQOu>
    a dcat:Dataset, prov:Entity ;
    dcterms:identifier "76409877634279609sQOu" ;
    rdfs:label         "Gesamtlieferung: Deutsche Fotothek - LIDO"@de ;
    dcterms:type       <http://www.lido-schema.org/> ;
    prov:wasAttributedTo <urn:ddbedm:provider:CJY7MSLPOPB7FTPC7JM5K2GGM5PBGLYI> .

<urn:ddbedm:xslt:6.18>
    a prov:SoftwareAgent ;
    dcterms:hasVersion   "6.18" ;
    prov:actedOnBehalfOf <http://www.deutsche-digitale-bibliothek.de> .

<urn:ddbedm:provider:CJY7MSLPOPB7FTPC7JM5K2GGM5PBGLYI>
    a prov:Agent, foaf:Organization ;
    foaf:name          "Deutsche Fotothek" ;
    schema:url         <http://www.deutschefotothek.de> ;
    dcterms:identifier "99900890" ;
    wdt:P791           "DE-2396" ;
    owl:sameAs         <http://ld.zdb-services.de/resource/organisations/DE-2396> .
```

The provider's ISIL is given as `wdt:P791` (Wikidata "ISIL") and linked to its record in the ZDB organisation database.

## 3. GND Work link provenance

GND Work links are made by GEMEA, not by DDB, so their provenance records the full activity: what ran, with what, and on which input.
Each linking run writes its links to a timestamped sub-graph of `graph/work`, split by the method that found the title span:

- `graph/work/<run>/rule-span`: spans found by rules over the ISBD title fields;
- `graph/work/<run>/model-span`: spans found by a named-entity recognition model.

Keeping the methods in separate graphs lets a query use only rule-based links, or compare the two.

| Activity | PROV-CRED type | Order | Used | Associated with |
| --- | --- | --- | --- | --- |
| Span extraction by rules | `provcred:DeterministicEnrichment` | 1 | the input records (SHA-256) | span extractor and rule set (versioned) |
| Span extraction by model | `provcred:ModelEnrichment` | 1 | the input records | span extractor and the NER model |
| Linking | `provcred:HeuristicEnrichment`, `mls:Run` | 2 | both span sets, the GND snapshot (SHA-256, date) | the linker (versioned), with its settings as `mls:HyperParameterSetting` |

`provcred:refinementOrder` numbers the steps of one enrichment chain, so the order in which the links were refined can be read from the graph.
The NER model is a `provcred:Model` with its identifier, version, model card, snapshot date, the domain it was trained on and the domain it is used in, and its published evaluation scores.
Each sub-graph is a `void:Dataset` with `prov:wasGeneratedBy` the linking run, `prov:wasDerivedFrom` its span set and the GND snapshot, its triple count, and the affected predicates (`mocho:manifests` among them).

To see one sub-graph, open it in **Browse**: [model-span graph of the run of 10 November 2026](https://gemea.ise.fiz-karlsruhe.de/spo?s=https%3A%2F%2Fgemea.ise.fiz-karlsruhe.de%2Fgraph%2Fwork%2F20261110T090205Z%2Fmodel-span&p=&o=&profile=4de3d4f3decb).

## 4. Querying provenance

The provenance of one record:

```sparql
PREFIX ddb-item: <http://www.deutsche-digitale-bibliothek.de/item/>
SELECT ?p ?o WHERE {
  GRAPH <https://gemea.ise.fiz-karlsruhe.de/graph/prov> {
    ddb-item:222NZKK63TNRLC2VETRV722VKBDSUVGL ?p ?o
  }
}
```

The provider and dataset of a record, one hop further:

```sparql
PREFIX prov:     <http://www.w3.org/ns/prov#>
PREFIX foaf:     <http://xmlns.com/foaf/0.1/>
PREFIX rdfs:     <http://www.w3.org/2000/01/rdf-schema#>
PREFIX ddb-item: <http://www.deutsche-digitale-bibliothek.de/item/>
SELECT ?dataset ?datasetLabel ?providerName WHERE {
  GRAPH <https://gemea.ise.fiz-karlsruhe.de/graph/prov> {
    ddb-item:222NZKK63TNRLC2VETRV722VKBDSUVGL prov:wasDerivedFrom ?dataset .
    ?dataset rdfs:label ?datasetLabel ;
             prov:wasAttributedTo ?provider .
    ?provider foaf:name ?providerName .
  }
}
```

Both run in the **Query** menu, or against the [SPARQL endpoint](https://gemea.ise.fiz-karlsruhe.de/sparql).

## 5. Limits and next release

- **No provenance of the transform runs yet.** Which GEMEA software version wrote `graph/ddbedm` and `graph/mocho` is not in the graph; until it is, the release manifest records the commit and input checksum of each release.
- **The chain is not end-to-end.** DDB publishes no data about its own mapping runs, so step 1 is described by the mapping version and ingest time only.

Changes already made for the next release:

- the CHO is derived from its **source record**, and the source record is part of the dataset;
- the mapping and the revision move to a shared node per dataset, source schema, mapping version and revision, with the mapping identified by schema and version (for example `urn:ddbedm:xslt:lido:6.18`);
- versions are given with `owl:versionInfo` instead of `dcterms:hasVersion`, since they are strings, not resources.

Changes decided but not built yet:

- the MOCHO object is linked to its DDB-EDM record by `prov:wasDerivedFrom` instead of `owl:sameAs`;
- each transform run is recorded as an activity (`provcred:DeterministicEnrichment`, order 0) with the commit of the software that ran it.
