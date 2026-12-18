---
title: "DDB-EDM"
nav_order: 20
---
# DDB-EDM

The DDB describes each object in DDB-EDM, its extension of the [Europeana Data Model (EDM)](https://pro.europeana.eu/page/edm-documentation) [[1]](#ref-1), and graph/ddbedm holds these records as the DDB delivers them, with malformed IRIs encoded and internal IDs replaced by `urn:` identifiers.
A DDB-EDM record is a small graph: the object itself, an `edm:ProvidedCHO`, is linked to the agents, places, concepts, events and time spans that describe it, and an `ore:Aggregation` adds who provides it and where its digital copies are.
This page shows how these parts are connected, using one real record: [Auguste Hüssener after Emma Körner, portrait of Theodor Körner](https://www.deutsche-digitale-bibliothek.de/item/DBLVUEY5S4WRSZX5YEN4HUZLIBK7D5CB), a stipple engraving of 1858 in the Stiftung Stadtmuseum Berlin.

## 1. Diagram conventions

The diagrams follow the W3C convention for RDF graphs: an ellipse is a resource, a rectangle is a literal value, and an arrow is a property, labelled with its prefixed name.
The colour of an ellipse gives the resource's class, which is also written under its name:

- white: `edm:ProvidedCHO`, the object
- teal: `edm:Agent`, a person or organisation
- orange: `edm:Event`
- red: `edm:TimeSpan`
- purple: `edm:Place`
- green: `skos:Concept`, a term from a vocabulary
- grey: `ore:Aggregation`, `edm:WebResource` (light) and the rights statement (dark)

Resources that have no IRI of their own in the DDB data carry an internal identifier, shortened here to eight characters.

| Prefix | Namespace |
|---|---|
| `ddbitem:` | `http://www.deutsche-digitale-bibliothek.de/item/` |
| `ddborg:` | `http://www.deutsche-digitale-bibliothek.de/organization/` |
| `edm:` | `http://www.europeana.eu/schemas/edm/` |
| `ore:` | `http://www.openarchives.org/ore/terms/` |
| `dc:` / `dcterms:` | `http://purl.org/dc/elements/1.1/` / `http://purl.org/dc/terms/` |
| `skos:` | `http://www.w3.org/2004/02/skos/core#` |
| `crm:` | `http://www.cidoc-crm.org/rdfs/cidoc_crm_v5.0.2_english_label.rdfs#` |
| `gnd:` | `http://d-nb.info/gnd/` |
| `aat:` | `http://vocab.getty.edu/aat/` |
| `geonames:` | `https://sws.geonames.org/` |
| `lido:` | `http://terminology.lido-schema.org/` |
| `vocnet:` | `http://ddb.vocnet.org/` |

## 2. The object and its descriptions

![The edm:ProvidedCHO of the record and its properties](/images/ddbedm-providedcho.svg)

The object links directly to the descriptions of its creator, place, subject and type, and to one event.
The same information often appears twice, once in a Dublin Core property and once in an EDM or DC Terms property:

- **Subject:** `dc:subject` and `dcterms:subject` both point to the GND concept *Porträt*.
- **Type:** `dc:type` and `edm:hasType` both point to the AAT concept *Porträt*; [Types in DDB-EDM](/ddb-edm/types) compares the two fields across the DDB.
- **Place:** `dcterms:spatial` points to Berlin in GeoNames, where the engraving was made; `edm:currentLocation`, where it is held, points to a place described only in the record.
- **Agent:** `dc:contributor` names the engraver, Auguste Hüssener, by her GND IRI; the same person is also the participant of the event (§3).

Some values stay literals: the title, the date as the provider wrote it, "1858 (Herstellung)", and `edm:type`, Europeana's broad media class.

## 3. Events, provider and digital copies

![The event, the aggregation and the web resources of the record](/images/ddbedm-context.svg)

The object reaches who, where and when through its event (`edm:hasMet`):

- **Who:** `crm:P11_had_participant` links the event to Auguste Hüssener, and `edm:wasPresentAt` links the agent back to the event.
- **Where:** `edm:happenedAt` links it to Berlin.
- **When:** `edm:occurredAt` links it to a time span with `edm:begin` and `edm:end`, both 1858.
- **What kind:** `edm:hasType` gives the LIDO event type. Here it is *unknown event*, although the date the provider wrote says "Herstellung" (production); [Metadata Quality](/03-metadata-quality) counts this as `CORTEX-21 event type lost`.

The `ore:Aggregation` links the object to its data provider, the Stiftung Stadtmuseum Berlin, which is typed by its DDB sector, *Museum*.
It also links to two web resources: the object's page at the provider (`edm:isShownAt`) and an image (`edm:hasView`), which carries the DDB media type *Image* and a rights statement, here the Public Domain Mark.

## 4. Further parts of DDB-EDM

DDB-EDM has more parts than one record uses [[2]](#ref-2):

- `edm:PhysicalThing` for the levels of a hierarchy, such as an archival series, reached with `dcterms:isPartOf`.
- `dcterms:ProvenanceStatement` for the owner of an object, and `dcterms:LinguisticSystem` for its language.
- The DDB's own properties for hierarchies, such as `ddb:hierarchyType` and `ddb:hierarchyPosition`.
- Links from an object to its holding organisation (`marcrel:rps`) and from a web resource to its funder (`marcrel:fnd`).
- Time spans as subjects: `dcterms:subject` can point to an agent, a place or a time span that the object is about.

## 5. References

<a id="ref-1"></a>[1] Rühle, S., Schulze, F., Büchner, M.: Applying a linked data compliant model: The usage of the Europeana Data Model by the Deutsche Digitale Bibliothek. In: Proceedings of the International Conference on Dublin Core and Metadata Applications. Dublin Core Metadata Initiative (2014). [https://doi.org/10.23106/dcmi.952136503](https://doi.org/10.23106/dcmi.952136503)

<a id="ref-2"></a>[2] Rühle, S.: Documentation of EDM Classes and Properties Used in DDB, version 1.1 (2021). Unpublished documentation of the Deutsche Digitale Bibliothek.
