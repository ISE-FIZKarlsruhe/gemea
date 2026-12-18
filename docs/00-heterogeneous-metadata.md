---
title: "Heterogeneous Metadata"
nav_order: 10
---
# Heterogeneous Metadata

GEMEA is built from the metadata that the German Digital Library (*Deutsche Digitale Bibliothek*, DDB) aggregates about cultural heritage objects and passes on, where licences allow, to Europeana.

Bringing together cultural heritage objects and metadata formats from hundreds of institutions is a demanding task: the result is "a set of highly heterogeneous metadata" [[3]](#ref-3).
Europeana first converted such metadata "to a very simple, flat, common-denominator format", an approach that "often sacrifices the richness of finer-grained metadata" [[3]](#ref-3).
The Europeana Data Model (EDM) was designed to reverse "this reductive approach" [[4]](#ref-4) (p. 4).
It lets data from diverse institutions be aggregated without requiring them to converge on a single source schema [[2]](#ref-2), and serves as "an anchor to which various finer-grained models can be attached, … while the data retain their original expressivity and richness" [[4]](#ref-4) (p. 5).
The DDB extended it as DDB-EDM, because not all the classes and properties it needed had been fully implemented in EDM at the time [[1]](#ref-1).
Together they meet the needs of an aggregated view: records from very different institutions are shown the same way, and the DDB portal offers a metadata search with faceted filtering across all of them.
EDM itself is designed to be specialised and to retain the richness of the source data; information is lost rather in the implemented subset of EDM and in the mapping of provider data into it.
Europeana's mapping guidelines implement "only the seven classes from the full model" [[5]](#ref-5) (p. 5), and the EDM Primer notes that a broad mapping "only allows capturing a minimalistic part of the original property's meaning" [[4]](#ref-4) (p. 19).
An aggregated view is the first level of aggregation.
To keep the distinctions and semantic nuances between institutions and objects, aggregation must also reach the data itself and lose as little as possible.
Domain experts' records carry centuries of cataloguing practice.
In DDB-EDM this shows as values on properties where a reader would not expect them, punctuation included.
The EDM Primer gives an example from the French Joconde catalogue, the creator "Leonardo di ser Piero da Vinci ; Vinci, dit Léonard de (dit)": "This is valuable, but there is no direct way to get full information about the artist" [[4]](#ref-4) (p. 14).
These values are not noise: they encode cataloguing conventions.
GEMEA keeps them and asks how the dataset itself can be aggregated without losing them.

The metadata is heterogeneous: it comes from hundreds of providers in seven sectors, in nine source formats, through mappings the DDB has revised over the years.
This page shows where that heterogeneity comes from. [Data Source](/01-parquet-source) describes how GEMEA reads the DDB export, and [Types in DDB and GEMEA](/02-types) shows one consequence in detail.

All counts are for the 27,526,560 digitised DDB records in GEMEA v2.0. "Digitised" is the DDB's own flag; 100,807 of these records have the media type No Digital Representation. Hover over a chart to see the numbers.

## 1. Providers and sectors

683 providers deliver to the DDB, from all 16 German federal states.
Each belongs to one of seven sectors: Archive, Library, Monument Preservation, Research, Media Library, Museum and Other.
The sectors differ in size and in how their records are spread over providers:

- The Museum sector has the most providers (311), the Archive sector the second most (185).
- The Library sector holds 18,570,245 records from 91 providers.
- In the Media Library sector, one provider holds 80.4 % of the records.

### Providers per sector

```lodeon-visualization
{"renderer":"plotly","figure":{"data":[{"type":"bar","orientation":"h","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[185,91,7,54,16,311,19],"marker":{"color":"#72b7b2"},"customdata":[[3638021,26.1,26],[18570245,16.3,18],[83572,40.2,5],[1227252,40.8,7],[1799838,80.4,3],[2117728,30.0,50],[89904,33.0,5]],"hovertemplate":"<b>%{y}</b><br>%{x} providers<br>%{customdata[0]:,} records<br>largest provider: %{customdata[1]} % of the records<br>%{customdata[2]} providers hold 90 % of the records<extra></extra>"}],"layout":{"paper_bgcolor":"#f6f8fa","plot_bgcolor":"#f6f8fa","font":{"color":"#24292f"},"height":380,"margin":{"l":170,"r":20,"t":20,"b":60},"xaxis":{"title":{"text":"Providers"},"gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"yaxis":{"autorange":"reversed","gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"showlegend":false,"hovermode":"closest"}}}
```

## 2. Source formats and mappings

Providers deliver their records in the metadata formats of their own cataloguing traditions, and the DDB maps each format to DDB-EDM with XSLT mappings.
Nine source formats occur. Four of them carry most records: METS/MODS (50.70 %), LIDO (18.21 %), MARCXML (17.02 %) and EAD (11.61 %).
LIDO is the only format used in all seven sectors.
For 151,628 Museum records (0.55 %), the export records no source format.

The DDB maintains its mappings over time: all but 11,923 records in GEMEA were mapped with one of four major mapping versions (2, 4, 5 and 6).
The mapping versions add a second source of variation: two records from the same source format can differ because they were mapped years apart.

### Source formats

```lodeon-visualization
{"renderer":"plotly","figure":{"data":[{"type":"bar","orientation":"h","y":["METS/MODS","LIDO","MARCXML","EAD","Dublin Core","(no source format)","EDM","DenkXML","index.meta","filmstandards.org OAI"],"x":[50.7,18.21,17.02,11.61,1.42,0.55,0.45,0.04,0.0,0.0],"marker":{"color":["#72b7b2","#72b7b2","#72b7b2","#72b7b2","#72b7b2","#d0d7de","#72b7b2","#72b7b2","#72b7b2","#72b7b2"]},"customdata":[[13956295,"Archive, Library, Research, Museum, Other","http://www.loc.gov/METS/"],[5011672,"Archive, Library, Monument Preservation, Research, Media Library, Museum, Other","http://www.lido-schema.org/"],[4685898,"Library, Research, Museum","http://www.loc.gov/MARC21/slim/"],[3195616,"Archive, Research","urn:isbn:1-931666-22-9"],[389552,"Archive, Library, Research, Museum, Other","http://purl.org/dc/elements/1.1/"],[151628,"Museum","(none)"],[123983,"Archive, Library, Research, Media Library, Other","http://www.europeana.eu/schemas/edm/"],[10538,"Monument Preservation","http://www.rjm.de/denkxweb/denkxml/"],[1367,"Research","index.meta"],[11,"Media Library","http://www.filmstandards.org/schemas/OAI/2.0/oai_dif/"]],"hovertemplate":"<b>%{y}</b><br>%{x} % of all records (%{customdata[0]:,})<br>sectors: %{customdata[1]}<br>%{customdata[2]}<extra></extra>"}],"layout":{"paper_bgcolor":"#f6f8fa","plot_bgcolor":"#f6f8fa","font":{"color":"#24292f"},"height":420,"margin":{"l":170,"r":20,"t":20,"b":60},"xaxis":{"title":{"text":"Share of all records"},"ticksuffix":" %","gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"yaxis":{"autorange":"reversed","gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"showlegend":false,"hovermode":"closest"}}}
```

## 3. From source record to cortex record

The DDB keeps every object it ingests as a *cortex* record: one JSON document that bundles what the portal needs for that object.
The XSLT mapping of the record's source format (§2) produces the DDB-EDM description, and the DDB stores it together with the parts derived from it:

| Part | What it holds | Read by GEMEA |
|---|---|---|
| `edm` | the DDB-EDM description of the object: an RDF graph written as JSON, one key per class (`ProvidedCHO`, `Agent`, `Event`, `Concept`, …) | yes, for graph/ddbedm and graph/mocho |
| `indexing-profile` | the facet names and values for the portal's search index | no |
| `view` | the fields the portal shows on the object page, with their German labels | partly: event labels for events that DDB-EDM gives as "unknown event" |
| `properties` | mapping version, dataset, ingest date and revision | yes, for provenance |
| `provider-info`, `aggregator-info` | the provider and the aggregator | yes, for provenance |
| `source` | the type and identifier of the provider's source record | yes, for provenance |

GEMEA reads cortex records, not the providers' source records.
For the objects the DDB flags as digitised, the cortex records were downloaded in bulk, one SQLite file per sector; [Data Source](/01-parquet-source) describes how GEMEA reads them.
What GEMEA finds in the data, including the values on unexpected properties, therefore describes the cortex records: the providers' metadata after the DDB's mapping.

## 4. DDB-EDM

All records arrive in GEMEA as DDB-EDM [[1]](#ref-1), the DDB's extension of the Europeana Data Model (EDM).

- It adds DDB properties for object hierarchies (`ddb:hierarchyType`, `ddb:hierarchyPosition`, `ddb:aggregationEntity`) and for the aggregator (`ddb:aggregator`).
- Every object is an `edm:ProvidedCHO`; what kind of object it is sits in four type fields (see [Types in DDB and GEMEA](/02-types)).
- The DDB mapping sends *refers to*, *is about* and *depicts* to one property, `dcterms:subject`, which is enough to separate what an object is about from its lifecycle, as the portal's search facets require [[1]](#ref-1).
- In the data, many agent names under `dc:creator` or `dc:contributor` carry the agent's role in brackets, e.g. "Name (Fotograf)".

GEMEA keeps DDB-EDM as delivered in graph/ddbedm, and aligns it to [MOCHO](/05-alignment) in graph/mocho, where each object gets a specific class and agent roles written in the name become typed links.

## 5. Acknowledgement

Many thanks to Daniel van Ross, who set up the bulk downloads from which the DDB SQLite files were prepared.

## References

<a id="ref-1"></a>[1] Stefanie Rühle, Francesca Schulze and Michael Büchner. 2014. Applying a linked data compliant model: The usage of the Europeana Data Model by the Deutsche Digitale Bibliothek. In *Proceedings of the International Conference on Dublin Core and Metadata Applications* (DC-2014). Dublin Core Metadata Initiative. [https://doi.org/10.23106/dcmi.952136503](https://doi.org/10.23106/dcmi.952136503)

<a id="ref-2"></a>[2] Europeana Foundation. Europeana Data Model. Europeana Confluence. [https://europeana.atlassian.net/wiki/spaces/EF/pages/2916974597/Europeana+Data+Model](https://europeana.atlassian.net/wiki/spaces/EF/pages/2916974597/Europeana+Data+Model)

<a id="ref-3"></a>[3] Antoine Isaac. 2012. Case Study: Enriching and Sharing Cultural Heritage Data in Europeana. W3C Semantic Web Use Cases. [https://www.w3.org/2001/sw/sweo/public/UseCases/Europeana/](https://www.w3.org/2001/sw/sweo/public/UseCases/Europeana/)

<a id="ref-4"></a>[4] Antoine Isaac (ed.). 2013. Europeana Data Model Primer. Europeana. [https://pro.europeana.eu/files/Europeana_Professional/Share_your_data/Technical_requirements/EDM_Documentation/EDM_Primer_130714.pdf](https://pro.europeana.eu/files/Europeana_Professional/Share_your_data/Technical_requirements/EDM_Documentation/EDM_Primer_130714.pdf)

<a id="ref-5"></a>[5] Kirsten de Hoog and Valentine Charles (eds.). 2016. Europeana Data Model – Mapping Guidelines v2.3. Europeana. [https://europeana.atlassian.net/wiki/download/attachments/4128407553/EDM_Mapping_Guidelines_v2.3_112016.pdf?version=1](https://europeana.atlassian.net/wiki/download/attachments/4128407553/EDM_Mapping_Guidelines_v2.3_112016.pdf?version=1)
