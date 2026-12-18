---
title: "Provenance"
nav_order: 60
---
# Provenance

Every triple in GEMEA comes from somewhere: a provider's record, DDB's mapping of that record, or a linking run that GEMEA added.
Provenance in GEMEA answers three questions:

1. **Where does a record come from?** Which institution delivered it, in which dataset and source format, and which DDB mapping turned it into DDB-EDM.
2. **When was it produced?** The DDB ingest time and the record's DDB revision.
3. **How was a GND Work link made?** Which method found the title, which software linked it, with which settings and against which GND snapshot.

All provenance is written in [PROV-O](https://www.w3.org/TR/prov-o/) to the named graph `https://gemea.ise.fiz-karlsruhe.de/graph/prov`.
The GND links are described with PROV-CRED ([Tan et al., 2026](https://ceur-ws.org/Vol-4293/paper67.pdf)), an extension of PROV-O for enrichment activities.

PROV-CRED starts from the observation that “KG construction is rarely a single, homogeneous pipeline… It is a mixture of methods with varying reliability and credibility, all writing to the same triple store, where a hallucinated fact looks exactly like a correctly-extracted one” (PROV-CRED poster, [Tan et al., 2026](https://ceur-ws.org/Vol-4293/paper67.pdf)).
GEMEA's GND Work links are such a mixture: the title in a record is found by rules or by a named-entity recognition model, and each link records which (§3).

![Four enrichment methods write to one knowledge graph; an LLM that retrieves the triples cannot see which method wrote them](/images/provcred-kg-pipeline.svg)

**Figure 1.** Four enrichment methods, from human editorial review to model inference, write to the same knowledge graph; once an LLM retrieves the triples, the method that wrote each one is no longer visible. The percentages are illustrative. From the PROV-CRED poster ([Tan et al., 2026](https://ceur-ws.org/Vol-4293/paper67.pdf)).

This page describes GEMEA v2.0: the full corpus with MOCHO v2.0, as served by the SPARQL endpoint.
The Goethe-Faust reference build of the v2.0 transform, a separate download, was built earlier and has the earlier record model (§2.3).

## 1. Provenance per pipeline step

![The GEMEA data pipeline and its named graphs](/public/img/gemea-resource.svg)

| Pipeline step | Output | Provenance recorded |
| --- | --- | --- |
| 1. cortex → DDB-EDM (serialisation of the DDB's DDB-EDM records) | `graph/ddbedm` | Per record: source record, dataset, DDB mapping (source format and version), revision, ingest time, provider (§2) |
| 2. DDB-EDM → MOCHO (GEMEA transform) | `graph/mocho` | `graph/mocho` as a whole is derived from `graph/ddbedm`; each MOCHO object is linked to its DDB-EDM record by `owl:sameAs`; each agent, place, concept and physical thing node that GEMEA mints is linked to its DDB-EDM node by `prov:wasDerivedFrom`; no run provenance yet (§5) |
| 3. → GND (Work linking) | `graph/work` | Per run: one activity per method, the software and model used, settings, inputs and the graph each run wrote (§3) |

## 2. Record provenance

Each DDB record carries the metadata of its own delivery.
GEMEA keeps it in seven kinds of nodes, without a separate activity per record: a per-record activity would add one node per record and no information that the ingest time does not already give.

```
CHO ──prov:wasDerivedFrom──► source record ──dcterms:isPartOf──► Dataset ──prov:wasAttributedTo──► Provider
    ──dcterms:isPartOf─────► edm-set ──prov:wasDerivedFrom──► Dataset
                                     ──prov:wasAttributedTo─► XSLT mapping ──prov:actedOnBehalfOf──► DDB
                                     ──owl:versionInfo──────► DDB revision
    ──prov:generatedAtTime─► ingest time
```

### 2.1 Nodes

| Node | Type | URI pattern |
| --- | --- | --- |
| CHO | (typed in `graph/ddbedm`) | `http://www.deutsche-digitale-bibliothek.de/item/<item-id>` |
| Source record | `prov:Entity` | `https://api.deutsche-digitale-bibliothek.de/2/items/<item-id>/source/record` |
| edm-set | `prov:Entity` | `urn:ddbedm:edm-set:<dataset-id>:<format>:<mapping-version>:<revision>` |
| Dataset | `dcat:Dataset`, `prov:Entity` | `urn:ddbedm:dataset:<dataset-id>` |
| XSLT mapping | `prov:SoftwareAgent` | `urn:ddbedm:xslt:<format>:<mapping-version>` |
| Provider | `prov:Agent`, `foaf:Organization` | `urn:ddbedm:provider:<provider-id>` |
| DDB | `prov:Agent`, `foaf:Organization` | `http://www.deutsche-digitale-bibliothek.de` |

- The **source record** is the provider's original record, which DDB keeps for each item.
  It conforms to its source format (for example LIDO), is part of the dataset, and carries the rights statement and the location of the item's digital copies.
  Several DDB items can share one source record; it is written once.
- The **edm-set** stands for the records that one DDB mapping made from one dataset at one revision.
  The mapping is identified by source format and mapping version, so the mapping and the revision are written once per set, not on every record.
  A record whose source record names no format gets the format `unknown`.
  A record without dataset, mapping version or revision gets no edm-set and keeps its mapping and revision on the CHO.
- `prov:generatedAtTime` is DDB's ingest time.
  `dcterms:references` names another DDB item when that item holds the record's source description.
- Dataset, edm-set, mapping, provider and DDB are shared by many records and described once.

### 2.2 Example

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
    prov:wasDerivedFrom  <https://api.deutsche-digitale-bibliothek.de/2/items/222NZKK63TNRLC2VETRV722VKBDSUVGL/source/record> ;
    dcterms:isPartOf     <urn:ddbedm:edm-set:76409877634279609sQOu:lido:6.18:43> ;
    prov:generatedAtTime "2026-01-07T15:40:43+0100"^^xsd:dateTime .

<https://api.deutsche-digitale-bibliothek.de/2/items/222NZKK63TNRLC2VETRV722VKBDSUVGL/source/record>
    a prov:Entity ;
    dcterms:isPartOf   <urn:ddbedm:dataset:76409877634279609sQOu> ;
    dcterms:conformsTo <http://www.lido-schema.org/> .
    # plus, for each digital copy, its dc:identifier, dc:title, dc:description, dcterms:rights and dcterms:source

<urn:ddbedm:edm-set:76409877634279609sQOu:lido:6.18:43>
    a prov:Entity ;
    prov:wasAttributedTo <urn:ddbedm:xslt:lido:6.18> ;
    owl:versionInfo      "43" ;
    prov:wasDerivedFrom  <urn:ddbedm:dataset:76409877634279609sQOu> .

<urn:ddbedm:dataset:76409877634279609sQOu>
    a dcat:Dataset, prov:Entity ;
    dcterms:identifier   "76409877634279609sQOu" ;
    rdfs:label           "Gesamtlieferung: Deutsche Fotothek - LIDO"@de ;
    dcterms:type         <http://www.lido-schema.org/> ;
    prov:wasAttributedTo <urn:ddbedm:provider:CJY7MSLPOPB7FTPC7JM5K2GGM5PBGLYI> .

<urn:ddbedm:xslt:lido:6.18>
    a prov:SoftwareAgent ;
    rdfs:label           "DDB XSLT LIDO 6.18" ;
    owl:versionInfo      "6.18" ;
    prov:actedOnBehalfOf <http://www.deutsche-digitale-bibliothek.de> .

<http://www.deutsche-digitale-bibliothek.de>
    a prov:Agent, foaf:Organization ;
    foaf:name "Deutsche Digitale Bibliothek" .

<urn:ddbedm:provider:CJY7MSLPOPB7FTPC7JM5K2GGM5PBGLYI>
    a prov:Agent, foaf:Organization ;
    foaf:name          "Deutsche Fotothek" ;
    schema:url         <http://www.deutschefotothek.de> ;
    dcterms:identifier "99900890" ;
    wdt:P791           "DE-2396" ;
    owl:sameAs         <http://ld.zdb-services.de/resource/organisations/DE-2396> .
```

The provider's ISIL is given with `wdt:P791` (Wikidata "ISIL") and linked to its record in the ZDB organisation database.
The ingest time is written with the offset as DDB delivers it (`+0100`); a valid `xsd:dateTime` needs `+01:00`, which is planned (§5).

### 2.3 The Goethe-Faust reference build

The Goethe-Faust reference build has the earlier record model:

- the CHO is a `prov:Entity` derived from the dataset directly, with no link to its source record;
- the CHO is attributed to the mapping `urn:ddbedm:xslt:<mapping-version>` (without the source format) and carries its revision as `dcterms:hasVersion`;
- the mapping carries its version as `dcterms:hasVersion`, and there is no edm-set.

Its dataset, provider and DDB nodes are the same as above.

## 3. GND Work link provenance

GND Work links are made by GEMEA, not by DDB, so their provenance records the full activity: what ran, with what, and on which input.
`graph/work` stands for the links and Works of the latest run.
Their triples sit in graphs of that run, `graph/work/<run>`, split by the method that found the title span:

- `graph/work/<run>/rule-span`: spans found by rules (ISBD title, ISBD other title, volume);
- `graph/work/<run>/model-span`: spans found by a named-entity recognition (NER) model.

Keeping the methods in separate graphs lets a query use only rule-based links, or compare the two.
GEMEA v2.0 serves the links of the linking run of 17 December 2026, `graph/work/20261217T110820Z`; for example, [browse its model-span graph](https://gemea.ise.fiz-karlsruhe.de/spo?s=https%3A%2F%2Fgemea.ise.fiz-karlsruhe.de%2Fgraph%2Fwork%2F20261217T110820Z%2Fmodel-span).

| Activity | PROV-CRED type | Order | Used | Associated with |
| --- | --- | --- | --- | --- |
| Span extraction by rules | `provcred:DeterministicEnrichment` | 1 | the input records (by SHA-256) | the span extractor (by version) and the rule baseline (by SHA-256) |
| Span extraction by model | `provcred:ModelEnrichment` | 1 | the input records | the span extractor and the NER model |
| Linking | `provcred:HeuristicEnrichment`, `mls:Run` | 2 | both span sets, the GND snapshot (by SHA-256) | the linker (by version), with its settings as `mls:HyperParameterSetting` |

`provcred:refinementOrder` numbers the steps of one enrichment chain, so the order in which the links were refined can be read from the graph.
The linking run names the predicates it adds with `provcred:affectedPredicate`: `mocho:manifests`, `crm:P70_documents` and `lrmoo:R80_performed`.
The NER model is a `provcred:Model` with its identifier, version, model card, snapshot date, the domain it was evaluated on and the domain it is used in, and its published evaluation scores.
The run graph `graph/work/<run>` is a `void:Dataset`, a `prov:specializationOf` of `graph/work`, generated by the linking run, with its triple count and the method graphs as `void:subset`.
Each method graph is a `void:Dataset` with `prov:wasGeneratedBy` the linking run, `prov:wasDerivedFrom` its span set and the GND snapshot, `prov:wasAttributedTo` the software that made it, and its triple count.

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

The dataset, provider and DDB mapping of a record, via its source record and edm-set:

```sparql
PREFIX prov:     <http://www.w3.org/ns/prov#>
PREFIX dcterms:  <http://purl.org/dc/terms/>
PREFIX foaf:     <http://xmlns.com/foaf/0.1/>
PREFIX rdfs:     <http://www.w3.org/2000/01/rdf-schema#>
PREFIX ddb-item: <http://www.deutsche-digitale-bibliothek.de/item/>
SELECT ?datasetLabel ?providerName ?mapping WHERE {
  GRAPH <https://gemea.ise.fiz-karlsruhe.de/graph/prov> {
    # the dataset through the source record, or through the edm-set if there is no source record
    OPTIONAL { ddb-item:222NZKK63TNRLC2VETRV722VKBDSUVGL prov:wasDerivedFrom ?source .
               ?source dcterms:isPartOf ?sourceDataset . }
    OPTIONAL { ddb-item:222NZKK63TNRLC2VETRV722VKBDSUVGL dcterms:isPartOf ?set .
               OPTIONAL { ?set prov:wasDerivedFrom ?setDataset . }
               OPTIONAL { ?set prov:wasAttributedTo ?xslt . ?xslt rdfs:label ?mapping . } }
    BIND(COALESCE(?sourceDataset, ?setDataset) AS ?dataset)
    OPTIONAL { ?dataset rdfs:label ?datasetLabel . }
    OPTIONAL { ?dataset prov:wasAttributedTo ?provider . ?provider foaf:name ?providerName . }
  }
}
```

Both run in the **Query** menu, or against the [SPARQL endpoint](https://gemea.ise.fiz-karlsruhe.de/sparql).

## 5. Limits and next steps

- **No provenance of the transform runs yet.** Which GEMEA software version wrote `graph/ddbedm` and `graph/mocho` is not in the graph.
- **Step 1 is described from the record side.** Each record names its DDB mapping, revision and ingest time; data about the mapping runs themselves is not published, so the chain does not yet reach end to end.

Decided, not built yet:

- the MOCHO object is linked to its DDB-EDM record by `prov:wasDerivedFrom` instead of `owl:sameAs`;
- each transform run is recorded as an activity (`provcred:DeterministicEnrichment`, order 0) with the commit of the software that ran it and the MOCHO release it targets;
- ingest times are written as valid `xsd:dateTime` values.
