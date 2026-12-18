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
This page shows where that heterogeneity comes from. [DDB-EDM](/ddb-edm/) shows how a DDB record is connected, and [Types in DDB-EDM](/ddb-edm/types) shows one consequence in detail.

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
{"renderer":"plotly","figure":{"data":[{"type":"bar","orientation":"h","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[185,91,7,54,16,311,19],"marker":{"color":"#a05195"},"customdata":[[3638021,26.1,26],[18570245,16.3,18],[83572,40.2,5],[1227252,40.8,7],[1799838,80.4,3],[2117728,30.0,50],[89904,33.0,5]],"hovertemplate":"<b>%{y}</b><br>%{x} providers<br>%{customdata[0]:,} records<br>largest provider: %{customdata[1]} % of the records<br>%{customdata[2]} providers hold 90 % of the records<extra></extra>"}],"layout":{"paper_bgcolor":"#f6f8fa","plot_bgcolor":"#f6f8fa","font":{"color":"#24292f"},"height":380,"margin":{"l":170,"r":20,"t":20,"b":60},"xaxis":{"title":{"text":"Providers"},"gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"yaxis":{"autorange":"reversed","gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"showlegend":false,"hovermode":"closest"}}}
```

**Figure 1.** Providers per sector. Hover over a bar for the sector's records, the largest provider's share and the number of providers that hold 90 % of the records.

### Records and providers per sector and federal state

The sectors differ within each federal state as well: in Hessen, one provider in Other delivers a single record and nine Library providers deliver 3,308,220.

```lodeon-visualization
{"renderer":"plotly","figure":{"data":[{"type":"heatmap","x":["Baden-Württemberg","Bayern","Berlin","Brandenburg","Bremen","Hamburg","Hessen","Mecklenburg-Vorpommern","Niedersachsen","Nordrhein-Westfalen","Rheinland-Pfalz","Saarland","Sachsen","Sachsen-Anhalt","Schleswig-Holstein","Thüringen","no state"],"y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"z":[[6.051,5.372,5.115,4.877,2.22,4.302,4.965,4.188,4.912,6.107,4.724,3.081,5.263,4.6,5.357,4.817,4.136],[6.457,6.488,6.265,3.032,3.673,6.007,6.52,3.722,6.04,6.35,4.326,4.187,6.281,5.719,5.612,5.388,null],[null,null,3.877,4.021,3.36,null,4.526,null,2.365,null,null,null,null,4.302,null,3.973,null],[null,2.322,5.716,4.153,2.393,2.581,5.596,4.413,4.673,5.145,2.986,null,4.836,4.113,0.477,3.482,null],[null,4.583,4.485,null,null,1.681,5.119,null,null,2.881,null,null,6.165,null,null,null,5.139],[4.844,5.229,6.091,4.475,4.512,4.976,4.779,4.261,5.112,4.859,3.944,4.053,5.112,4.335,4.42,4.02,null],[null,3.384,3.25,4.522,null,null,0.0,null,null,3.912,null,null,4.473,4.163,null,null,null]],"text":[["1.1M<br>(24)","236k<br>(20)","130k<br>(27)","75k<br>(7)","166<br>(2)","20k<br>(6)","92k<br>(14)","15k<br>(2)","82k<br>(9)","1.3M<br>(36)","53k<br>(6)","1.2k<br>(4)","183k<br>(12)","40k<br>(5)","228k<br>(6)","66k<br>(4)","14k<br>(1)"],["2.9M<br>(10)","3.1M<br>(8)","1.8M<br>(13)","1.1k<br>(1)","4.7k<br>(3)","1.0M<br>(3)","3.3M<br>(9)","5.3k<br>(1)","1.1M<br>(7)","2.2M<br>(13)","21k<br>(9)","15k<br>(2)","1.9M<br>(4)","523k<br>(1)","409k<br>(3)","244k<br>(4)",""],["","","7.5k<br>(1)","10k<br>(1)","2.3k<br>(1)","","34k<br>(1)","","232<br>(1)","","","","","20k<br>(1)","","9.4k<br>(1)",""],["","210<br>(1)","520k<br>(7)","14k<br>(2)","247<br>(1)","381<br>(2)","394k<br>(6)","26k<br>(1)","47k<br>(5)","139k<br>(11)","968<br>(3)","","69k<br>(4)","13k<br>(2)","3<br>(1)","3.0k<br>(8)",""],["","38k<br>(1)","31k<br>(3)","","","48<br>(1)","132k<br>(5)","","","761<br>(1)","","","1.5M<br>(3)","","","","138k<br>(2)"],["70k<br>(14)","169k<br>(12)","1.2M<br>(45)","30k<br>(21)","33k<br>(3)","95k<br>(6)","60k<br>(12)","18k<br>(5)","130k<br>(31)","72k<br>(27)","8.8k<br>(7)","11k<br>(9)","129k<br>(25)","22k<br>(9)","26k<br>(31)","10k<br>(54)",""],["","2.4k<br>(1)","1.8k<br>(7)","33k<br>(3)","","","1<br>(1)","","","8.2k<br>(5)","","","30k<br>(1)","15k<br>(1)","","",""]],"texttemplate":"%{text}","textfont":{"size":10},"customdata":[[[1124366,24],[235776,20],[130401,27],[75281,7],[166,2],[20063,6],[92361,14],[15422,2],[81663,9],[1278263,36],[52906,6],[1205,4],[183395,12],[39792,5],[227705,6],[65580,4],[13676,1]],[[2865199,10],[3072737,8],[1842618,13],[1077,1],[4706,3],[1015989,3],[3308220,9],[5273,1],[1095258,7],[2236857,13],[21183,9],[15397,2],[1909106,4],[523494,1],[408876,3],[244255,4],[0,0]],[[0,0],[0,0],[7540,1],[10500,1],[2293,1],[0,0],[33586,1],[0,0],[232,1],[0,0],[0,0],[0,0],[0,0],[20031,1],[0,0],[9390,1],[0,0]],[[0,0],[210,1],[519843,7],[14209,2],[247,1],[381,2],[394314,6],[25869,1],[47110,5],[139488,11],[968,3],[0,0],[68595,4],[12984,2],[3,1],[3031,8],[0,0]],[[0,0],[38272,1],[30528,3],[0,0],[0,0],[48,1],[131530,5],[0,0],[0,0],[761,1],[0,0],[0,0],[1460847,3],[0,0],[0,0],[0,0],[137852,2]],[[69848,14],[169458,12],[1233321,45],[29865,21],[32516,3],[94580,6],[60156,12],[18248,5],[129539,31],[72341,27],[8785,7],[11310,9],[129374,25],[21630,9],[26289,31],[10468,54],[0,0]],[[0,0],[2421,1],[1780,7],[33295,3],[0,0],[0,0],[1,1],[0,0],[0,0],[8164,5],[0,0],[0,0],[29687,1],[14556,1],[0,0],[0,0],[0,0]]],"colorscale":[[0.0,"#72b7b2"],[0.42857142857142855,"#72b7b2"],[0.42857142857142855,"#54a24b"],[0.5714285714285714,"#54a24b"],[0.5714285714285714,"#f58518"],[0.7142857142857143,"#f58518"],[0.7142857142857143,"#e45756"],[0.8571428571428571,"#e45756"],[0.8571428571428571,"#a05195"],[1.0,"#a05195"]],"zmin":0,"zmax":7,"xgap":2,"ygap":2,"hoverongaps":false,"colorbar":{"title":{"text":"records"},"tickvals":[0,3,4,5,6,7],"ticktext":["1","1k","10k","100k","1M","10M"]},"hovertemplate":"<b>%{y}</b>, %{x}<br>%{customdata[0]:,} records<br>%{customdata[1]} providers<extra></extra>"}],"layout":{"paper_bgcolor":"#f6f8fa","plot_bgcolor":"#f6f8fa","font":{"color":"#24292f"},"height":420,"margin":{"l":170,"r":20,"t":20,"b":140},"xaxis":{"tickangle":-45,"showgrid":false,"gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"yaxis":{"autorange":"reversed","showgrid":false,"gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"hovermode":"closest"}}}
```

**Figure 2.** Records (and, in brackets, providers) per sector and federal state; the colour shows the order of magnitude of the records: under 1,000 teal, from 1,000 green, from 10,000 orange, from 100,000 red, from 1 million purple. "No state" holds providers without a seat in a federal state.

## 2. Source formats and mappings

Providers deliver their records in the metadata formats of their own cataloguing traditions, and the DDB maps each format to DDB-EDM with XSLT mappings.
Nine source formats occur. Four of them carry most records: METS/MODS (50.70 %), LIDO (18.21 %), MARCXML (17.02 %) and EAD (11.61 %).
LIDO is the only format used in all seven sectors.
For 151,628 Museum records (0.55 %), the export records no source format.

The DDB maintains its mappings over time: all but 11,923 records in GEMEA were mapped with one of four major mapping versions (2, 4, 5 and 6).
The mapping versions add a second source of variation: two records from the same source format can differ because they were mapped years apart.

### Source formats

```lodeon-visualization
{"renderer":"plotly","figure":{"data":[{"type":"bar","orientation":"h","y":["METS/MODS","LIDO","MARCXML","EAD","Dublin Core","(no source format)","EDM","DenkXML","index.meta","filmstandards.org OAI"],"x":[50.7,18.21,17.02,11.61,1.42,0.55,0.45,0.04,0.0,0.0],"marker":{"color":["#a05195","#a05195","#a05195","#a05195","#a05195","#d0d7de","#a05195","#a05195","#a05195","#a05195"]},"customdata":[[13956295,"Archive, Library, Research, Museum, Other","http://www.loc.gov/METS/"],[5011672,"Archive, Library, Monument Preservation, Research, Media Library, Museum, Other","http://www.lido-schema.org/"],[4685898,"Library, Research, Museum","http://www.loc.gov/MARC21/slim/"],[3195616,"Archive, Research","urn:isbn:1-931666-22-9"],[389552,"Archive, Library, Research, Museum, Other","http://purl.org/dc/elements/1.1/"],[151628,"Museum","(none)"],[123983,"Archive, Library, Research, Media Library, Other","http://www.europeana.eu/schemas/edm/"],[10538,"Monument Preservation","http://www.rjm.de/denkxweb/denkxml/"],[1367,"Research","index.meta"],[11,"Media Library","http://www.filmstandards.org/schemas/OAI/2.0/oai_dif/"]],"hovertemplate":"<b>%{y}</b><br>%{x} % of all records (%{customdata[0]:,})<br>sectors: %{customdata[1]}<br>%{customdata[2]}<extra></extra>"}],"layout":{"paper_bgcolor":"#f6f8fa","plot_bgcolor":"#f6f8fa","font":{"color":"#24292f"},"height":420,"margin":{"l":170,"r":20,"t":20,"b":60},"xaxis":{"title":{"text":"Share of all records"},"ticksuffix":" %","gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"yaxis":{"autorange":"reversed","gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"showlegend":false,"hovermode":"closest"}}}
```

**Figure 3.** Source metadata formats, as a share of all records. Hover over a bar for the records, the sectors and the format's schema identifier.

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
For the objects the DDB flags as digitised, the cortex records were downloaded in bulk, one SQLite file per sector.
What GEMEA finds in the data, including the values on unexpected properties, therefore describes the cortex records: the providers' metadata after the DDB's mapping.

## 4. DDB-EDM

All records arrive in GEMEA as DDB-EDM [[1]](#ref-1), the DDB's extension of the Europeana Data Model (EDM).

- It adds DDB properties for object hierarchies (`ddb:hierarchyType`, `ddb:hierarchyPosition`, `ddb:aggregationEntity`) and for the aggregator (`ddb:aggregator`).
- Every object is an `edm:ProvidedCHO`; what kind of object it is sits in four type fields (see [Types in DDB-EDM](/ddb-edm/types)).
- The DDB mapping sends *refers to*, *is about* and *depicts* to one property, `dcterms:subject`, which is enough to separate what an object is about from its lifecycle, as the portal's search facets require [[1]](#ref-1).
- In the data, many agent names under `dc:creator` or `dc:contributor` carry the agent's role in brackets, e.g. "Name (Fotograf)".

GEMEA keeps DDB-EDM in graph/ddbedm, with malformed IRIs encoded and internal IDs replaced by `urn:` identifiers, and aligns it to [MOCHO](/05-alignment) in graph/mocho, where each object gets a specific class and agent roles written in the name become typed links.

## References

<a id="ref-1"></a>[1] Stefanie Rühle, Francesca Schulze and Michael Büchner. 2014. Applying a linked data compliant model: The usage of the Europeana Data Model by the Deutsche Digitale Bibliothek. In *Proceedings of the International Conference on Dublin Core and Metadata Applications* (DC-2014). Dublin Core Metadata Initiative. [https://doi.org/10.23106/dcmi.952136503](https://doi.org/10.23106/dcmi.952136503)

<a id="ref-2"></a>[2] Europeana Foundation. Europeana Data Model. Europeana Confluence. [https://europeana.atlassian.net/wiki/spaces/EF/pages/2916974597/Europeana+Data+Model](https://europeana.atlassian.net/wiki/spaces/EF/pages/2916974597/Europeana+Data+Model)

<a id="ref-3"></a>[3] Antoine Isaac. 2012. Case Study: Enriching and Sharing Cultural Heritage Data in Europeana. W3C Semantic Web Use Cases. [https://www.w3.org/2001/sw/sweo/public/UseCases/Europeana/](https://www.w3.org/2001/sw/sweo/public/UseCases/Europeana/)

<a id="ref-4"></a>[4] Antoine Isaac (ed.). 2013. Europeana Data Model Primer. Europeana. [https://pro.europeana.eu/files/Europeana_Professional/Share_your_data/Technical_requirements/EDM_Documentation/EDM_Primer_130714.pdf](https://pro.europeana.eu/files/Europeana_Professional/Share_your_data/Technical_requirements/EDM_Documentation/EDM_Primer_130714.pdf)

<a id="ref-5"></a>[5] Kirsten de Hoog and Valentine Charles (eds.). 2016. Europeana Data Model – Mapping Guidelines v2.3. Europeana. [https://europeana.atlassian.net/wiki/download/attachments/4128407553/EDM_Mapping_Guidelines_v2.3_112016.pdf?version=1](https://europeana.atlassian.net/wiki/download/attachments/4128407553/EDM_Mapping_Guidelines_v2.3_112016.pdf?version=1)
