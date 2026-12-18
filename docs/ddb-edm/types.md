---
title: "Types in DDB-EDM"
nav_order: 10
---
# Types in DDB-EDM

A DDB record says what kind of object it describes in four different fields: the media type, the hierarchy type, `dc:type` and `edm:hasType`.
They answer different questions, use different vocabularies, and each of the seven DDB sectors fills them in its own way, following its own cataloguing practice.
This page shows what each field holds, and how GEMEA uses them: graph/ddbedm keeps all four as DDB delivers them (only malformed IRIs are encoded), and graph/mocho derives a class for each object from them.

All counts are for the 27,526,560 DDB records in GEMEA v2.0. Hover over a chart to see the numbers.

## 1. Four type fields

**Table 1.** The four type fields of a DDB record and how GEMEA keeps them.

| Field | What it says | Values | In graph/ddbedm | In graph/mocho |
|---|---|---|---|---|
| Media type | the form of the digital copy: Image, Text, Audio, Video, 3D Model, or no digital copy | DDB's media type vocabulary, 6 values | `edm:type` literal, such as `"IMAGE"` | `mocho:mediaType`, an IRI of the vocabulary |
| Hierarchy type | the object's place in a structure: an issue of a journal, a chapter, an archival file | DDB's hierarchy type vocabulary, 31 values in GEMEA | `ddb:hierarchyType` literal code | `mocho:hierarchyType`, an IRI of the vocabulary |
| `dc:type` | the kind of object in the provider's terms, such as "Fotografie" or "Sachakte" | free text, or the IRI of an authority concept | `dc:type` | not written; it stays in graph/ddbedm |
| `edm:hasType` | the same as `dc:type`, as a concept | an authority IRI, an IRI of the DDB vocabulary (vocnet), or a concept described only in the record | `edm:hasType` | `edm:hasType`, IRI values only |

graph/mocho adds a fifth: the object's class (`rdf:type`), which GEMEA derives from the sector, the media type and the hierarchy type ([§5](#5-type-fields-in-gemea)).

## 2. Media type: Image everywhere, Text in the Library

The media type is the one field every sector fills: all but 66 records carry it.
Across the corpus, 71.15 % of the records are Text and 28.18 % Image, but the Library alone makes Text the majority:

- **Library:** 96.67 % of its 18.6 million records are Text.
- **All other sectors:** Image is the largest share, from 64.15 % in Research to 100 % in Monument Preservation.
- **Archive and Research** have a large Text share as well (31.47 % and 35.77 %).
- **Audio and Video** are below 1 % in every sector; the Museum and the Media Library have the most Audio records (15,717 and 14,134).
- **No Digital Representation** matters only in the Museum: 100,331 records (4.74 %) describe objects without a digital copy.

### Media type per sector

```lodeon-visualization
{"renderer":"plotly","figure":{"data":[{"type":"bar","orientation":"h","name":"Text","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[31.47,96.67,0.0,35.77,0.09,1.5,16.01],"customdata":[1145030,17951874,0,439036,1657,31854,14397],"hovertemplate":"%{y}<br>Text: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#72b7b2"}},{"type":"bar","orientation":"h","name":"Image","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[68.15,3.14,100.0,64.15,98.82,92.98,83.88],"customdata":[2479304,583398,83571,787336,1778580,1969095,75410],"hovertemplate":"%{y}<br>Image: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#f58518"}},{"type":"bar","orientation":"h","name":"No Digital Representation","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.01,0.0,0.0,0.0,0.0,4.74,0.0],"customdata":[468,7,1,0,0,100331,0],"hovertemplate":"%{y}<br>No Digital Representation: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#8c959f"}},{"type":"bar","orientation":"h","name":"Audio","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.35,0.0,0.0,0.06,0.79,0.74,0.0],"customdata":[12641,674,0,764,14134,15717,4],"hovertemplate":"%{y}<br>Audio: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#e45756"}},{"type":"bar","orientation":"h","name":"Video","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.02,0.18,0.0,0.01,0.3,0.03,0.04],"customdata":[578,34231,0,116,5462,667,36],"hovertemplate":"%{y}<br>Video: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#a05195"}},{"type":"bar","orientation":"h","name":"3D Model","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.0,0.0,0.0,0.0,0.0,0.0,0.06],"customdata":[0,1,0,0,0,63,57],"hovertemplate":"%{y}<br>3D Model: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#54a24b"}},{"type":"bar","orientation":"h","name":"(none)","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.0,0.0,0.0,0.0,0.0,0.0,0.0],"customdata":[0,60,0,0,5,1,0],"hovertemplate":"%{y}<br>(none): %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#d0d7de"}}],"layout":{"paper_bgcolor":"#f6f8fa","plot_bgcolor":"#f6f8fa","font":{"color":"#24292f"},"barmode":"stack","height":420,"margin":{"l":150,"r":20,"t":20,"b":60},"xaxis":{"title":{"text":"Share of the sector's records"},"ticksuffix":" %","range":[0,100],"gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"yaxis":{"autorange":"reversed","gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"legend":{"orientation":"h","y":-0.2},"hovermode":"closest"}}}
```

**Figure 1.** Media type per sector, as a share of the sector's records.

## 3. Hierarchy type: two vocabularies in two sectors

The hierarchy type is used in four of the seven sectors.
5,888,550 records (21.39 %) have none, and three sectors do not use it at all; the light grey segments of Figure 2 give the share per sector.

Where it is filled, the Archive and the Library use different parts of the vocabulary:

- **Archive:** archival levels. 83.24 % of the Archive's records are a File, 4.56 % a Part and 4.20 % an Issue; the rest are rare.
- **Library:** bibliographic parts, spread over 27 types, given as shares of the Library's records: Issue (30.27 %), Article (16.68 %), Chapter (14.35 %), Monograph (13.01 %), Section (12.10 %).
- **Research and Other:** a few bibliographic types, mostly Section (28.70 % and 12.55 % of their records).

So the hierarchy type can type objects mainly in the Archive and the Library, and for part of the records in Research and Other; in the Archive it mostly separates files from everything else.

### Hierarchy type per sector

The chart shows the six most frequent hierarchy types of the corpus by name and groups the others.

```lodeon-visualization
{"renderer":"plotly","figure":{"data":[{"type":"bar","orientation":"h","name":"Issue","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[4.2,30.27,0.0,0.63,0.0,0.0,0.0],"customdata":[152722,5620537,0,7713,0,0,0],"hovertemplate":"%{y}<br>Issue: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#72b7b2"}},{"type":"bar","orientation":"h","name":"Article","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.0,16.68,0.0,0.0,0.0,0.0,0.0],"customdata":[0,3098229,0,1,0,0,0],"hovertemplate":"%{y}<br>Article: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#f58518"}},{"type":"bar","orientation":"h","name":"File","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[83.24,0.0,0.0,0.12,0.0,0.0,0.0],"customdata":[3028126,0,0,1469,0,0,0],"hovertemplate":"%{y}<br>File: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#e45756"}},{"type":"bar","orientation":"h","name":"Chapter","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.32,14.35,0.0,3.88,0.0,0.0,0.0],"customdata":[11497,2664050,0,47671,0,0,0],"hovertemplate":"%{y}<br>Chapter: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#a05195"}},{"type":"bar","orientation":"h","name":"Section","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.02,12.1,0.0,28.7,0.0,0.0,12.55],"customdata":[676,2246940,0,352274,0,0,11283],"hovertemplate":"%{y}<br>Section: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#54a24b"}},{"type":"bar","orientation":"h","name":"Monograph","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.04,13.01,0.0,0.54,0.0,0.0,2.93],"customdata":[1428,2416560,0,6610,0,0,2631],"hovertemplate":"%{y}<br>Monograph: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#57606a"}},{"type":"bar","orientation":"h","name":"Other types","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[5.85,8.94,0.0,7.64,0.0,0.0,0.71],"customdata":[212696,1660528,0,93727,0,0,642],"hovertemplate":"%{y}<br>Other types: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#8c959f"}},{"type":"bar","orientation":"h","name":"no hierarchy type","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[6.35,4.65,100.0,58.49,100.0,100.0,83.81],"customdata":[230876,863401,83572,717787,1799838,2117728,75348],"hovertemplate":"%{y}<br>no hierarchy type: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#d0d7de"},"text":["6.35 %","4.65 %","100.00 %","58.49 %","100.00 %","100.00 %","83.81 %"],"textposition":"inside","insidetextanchor":"middle","textangle":0,"constraintext":"none","textfont":{"color":"#24292f"}}],"layout":{"paper_bgcolor":"#f6f8fa","plot_bgcolor":"#f6f8fa","font":{"color":"#24292f"},"barmode":"stack","height":420,"margin":{"l":150,"r":20,"t":20,"b":60},"xaxis":{"title":{"text":"Share of the sector's records"},"ticksuffix":" %","range":[0,100],"gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"yaxis":{"autorange":"reversed","gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"legend":{"orientation":"h","y":-0.2},"hovermode":"closest"}}}
```

**Figure 2.** Hierarchy type per sector: the six most frequent hierarchy types of the corpus, the other types, and, in light grey with its share, the records without a hierarchy type.

## 4. `dc:type` and `edm:hasType`: the provider's own types

`dc:type` and `edm:hasType` carry the kind of object in the provider's own terms, as text, as an authority IRI, or both.
Nearly every record outside the Library and the Archive has both fields, and where it has both, they mostly say the same thing.

- **`edm:hasType` adds links mainly in the Archive.** Part of what looks like an authority link in `edm:hasType` is the DDB's own hierarchy type, mostly restated with an IRI from the DDB vocabulary vocnet. Without it, `edm:hasType` is linked far more often than `dc:type` only in the Archive (61.81 % against 5.75 % of the records) and somewhat more often in the Library (31.74 % against 24.97 %); in the other sectors both fields are linked about equally often.
- **`dc:type` text is most detailed in the Museum.** Museum records use 48,484 distinct `dc:type` texts, about eleven times as many as the next sector, the Media Library (4,349).

**Table 2.** `dc:type` and `edm:hasType` per sector: shares of the sector's records, and the number of distinct `dc:type` texts.

| Sector | Records with `dc:type` | `dc:type` with an IRI | Distinct `dc:type` texts | `edm:hasType` with an IRI (any vocabulary) | `edm:hasType` with an IRI, without vocnet |
|---|---:|---:|---:|---:|---:|
| Archive | 79.16 % | 5.75 % | 582 | 67.67 % | 61.81 % |
| Library | 85.95 % | 24.97 % | 2,724 | 83.36 % | 31.74 % |
| Monument Preservation | 100 % | 24.06 % | 2,105 | 26.23 % | 26.23 % |
| Research | 100 % | 53.00 % | 2,300 | 94.69 % | 53.27 % |
| Media Library | 100 % | 86.34 % | 4,349 | 87.39 % | 87.39 % |
| Museum | 99.97 % | 30.24 % | 48,484 | 30.73 % | 30.24 % |
| Other | 100 % | 49.81 % | 673 | 66.25 % | 50.06 % |

### Type fields per record

Outside the Archive and the Library, almost every record has both fields.
Every record in the corpus that has only `edm:hasType` is in the Archive, where they make up 20.79 % of the records; in the Library, 14.05 % of the records have neither field.

```lodeon-visualization
{"renderer":"plotly","figure":{"data":[{"type":"bar","orientation":"h","name":"both fields","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[78.51,85.26,99.45,100.0,99.94,99.92,100.0],"customdata":[2856188,15833777,83110,1227199,1798697,2115950,89903],"hovertemplate":"%{y}<br>both fields: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#72b7b2"},"legendgroup":"both fields","showlegend":true},{"type":"bar","orientation":"h","name":"only dc:type","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.65,0.68,0.55,0.0,0.06,0.06,0.0],"customdata":[23683,126497,462,37,1136,1218,0],"hovertemplate":"%{y}<br>only dc:type: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#f58518"},"legendgroup":"only dc:type","showlegend":true},{"type":"bar","orientation":"h","name":"only edm:hasType","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[20.79,0.0,0.0,0.0,0.0,0.0,0.0],"customdata":[756281,0,0,0,0,0,0],"hovertemplate":"%{y}<br>only edm:hasType: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#a05195"},"legendgroup":"only edm:hasType","showlegend":true},{"type":"bar","orientation":"h","name":"neither","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.05,14.05,0.0,0.0,0.0,0.03,0.0],"customdata":[1869,2609971,0,16,5,560,1],"hovertemplate":"%{y}<br>neither: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#d0d7de"},"legendgroup":"neither","showlegend":true}],"layout":{"paper_bgcolor":"#f6f8fa","plot_bgcolor":"#f6f8fa","font":{"color":"#24292f"},"barmode":"stack","height":420,"margin":{"l":150,"r":20,"t":20,"b":60},"xaxis":{"title":{"text":"Share of the sector's records"},"ticksuffix":" %","range":[0,100],"gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"yaxis":{"autorange":"reversed","gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"legend":{"orientation":"h","y":-0.2},"hovermode":"closest"}}}
```

**Figure 3.** Type fields per record: both fields, only `dc:type`, only `edm:hasType`, or neither, as a share of the sector's records.

### Encoding of the type fields

`dc:type` is mostly text, except in Research and the Media Library, where most values are IRIs.
`edm:hasType` is never plain text: where it has no IRI, its value is a concept described only in the record.
The shares are of each field's values, not of records.

```lodeon-visualization
{"renderer":"plotly","figure":{"data":[{"type":"bar","orientation":"h","name":"text","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[91.24,70.94,81.1,44.18,15.17,69.76,61.79],"customdata":[2778940,11322551,86261,631512,279042,1476855,72870],"hovertemplate":"%{y}<br>text: %{x:.2f} % (%{customdata:,} values)<extra></extra>","marker":{"color":"#f58518"},"legendgroup":"text","showlegend":true},{"type":"bar","orientation":"h","name":"IRI, described in the record","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[8.75,6.36,18.9,53.83,77.49,30.19,38.21],"customdata":[266543,1014978,20107,769470,1425484,639181,45071],"hovertemplate":"%{y}<br>IRI, described in the record: %{x:.2f} % (%{customdata:,} values)<extra></extra>","marker":{"color":"#72b7b2"},"legendgroup":"IRI, described in the record","showlegend":true},{"type":"bar","orientation":"h","name":"IRI only","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.01,22.7,0.0,2.0,7.34,0.05,0.0],"customdata":[325,3622745,0,28552,135112,1132,0],"hovertemplate":"%{y}<br>IRI only: %{x:.2f} % (%{customdata:,} values)<extra></extra>","marker":{"color":"#54a24b"},"legendgroup":"IRI only","showlegend":true},{"type":"bar","orientation":"h","name":"a concept described only in the record (no IRI)","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[33.4,4.66,78.98,8.38,14.95,69.03,49.25],"customdata":[1265402,772338,83156,119812,278332,1465396,58090],"hovertemplate":"%{y}<br>a concept described only in the record (no IRI): %{x:.2f} % (%{customdata:,} values)<extra></extra>","marker":{"color":"#a05195"},"legendgroup":"a concept described only in the record (no IRI)","showlegend":true,"xaxis":"x2","yaxis":"y2"},{"type":"bar","orientation":"h","name":"IRI, described in the record","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[66.6,95.34,21.02,91.62,85.05,30.97,50.75],"customdata":[2522911,15803380,22131,1309685,1583326,657358,59851],"hovertemplate":"%{y}<br>IRI, described in the record: %{x:.2f} % (%{customdata:,} values)<extra></extra>","marker":{"color":"#72b7b2"},"legendgroup":"IRI, described in the record","showlegend":false,"xaxis":"x2","yaxis":"y2"}],"layout":{"paper_bgcolor":"#f6f8fa","plot_bgcolor":"#f6f8fa","font":{"color":"#24292f"},"barmode":"stack","height":420,"margin":{"l":150,"r":20,"t":40,"b":60},"xaxis":{"title":{"text":"Share of the field's values"},"ticksuffix":" %","range":[0,100],"gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de","domain":[0,0.47]},"yaxis":{"autorange":"reversed","gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"legend":{"orientation":"h","y":-0.2},"hovermode":"closest","xaxis2":{"title":{"text":"Share of the field's values"},"ticksuffix":" %","range":[0,100],"gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de","domain":[0.53,1],"anchor":"y2"},"yaxis2":{"autorange":"reversed","gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de","anchor":"x2","matches":"y","showticklabels":false},"annotations":[{"text":"dc:type","x":0.235,"y":1.06,"xref":"paper","yref":"paper","showarrow":false,"font":{"size":14}},{"text":"edm:hasType","x":0.765,"y":1.06,"xref":"paper","yref":"paper","showarrow":false,"font":{"size":14}}]}}}
```

**Figure 4.** Encoding of the `dc:type` values (left) and the `edm:hasType` values (right), as a share of each field's values.

### Authority files the type fields link to

In `edm:hasType`, GND is the most frequent authority file in every sector except Research, where AAT leads, and the Museum, where AAT and GND are about equal.
In `dc:type`, the leading file varies more: GND in Monument Preservation, the Media Library and Other, AAT in Research and narrowly in the Archive, AAT and GND about equal in the Museum, and Wikidata in the Library.
The grey part of each `edm:hasType` bar is the DDB's own vocnet vocabulary, mostly the hierarchy type restated, not an outside authority.
A record linked to two authority files counts under both, so a bar can be slightly longer than the share in Table 2.

```lodeon-visualization
{"renderer":"plotly","figure":{"data":[{"type":"bar","orientation":"h","name":"GND","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[2.89,4.79,24.06,13.47,77.97,14.76,48.73],"customdata":[105035,889765,20107,165337,1403317,312602,43814],"hovertemplate":"%{y}<br>GND: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#72b7b2"},"legendgroup":"GND","showlegend":false},{"type":"bar","orientation":"h","name":"AAT","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[3.43,0.63,0.0,40.61,2.25,15.47,1.07],"customdata":[124802,116907,0,498363,40579,327633,966],"hovertemplate":"%{y}<br>AAT: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#f58518"},"legendgroup":"AAT","showlegend":false},{"type":"bar","orientation":"h","name":"Wikidata","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.01,19.55,0.0,0.0,6.11,0.0,0.0],"customdata":[259,3631051,0,0,109999,78,0],"hovertemplate":"%{y}<br>Wikidata: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#a05195"},"legendgroup":"Wikidata","showlegend":false},{"type":"bar","orientation":"h","name":"filmportal","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.0,0.0,0.0,0.0,0.0,0.0,0.0],"customdata":[0,0,0,0,0,0,0],"hovertemplate":"%{y}<br>filmportal: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#54a24b"},"legendgroup":"filmportal","showlegend":false},{"type":"bar","orientation":"h","name":"DDB vocnet (mostly the hierarchy type)","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.0,0.0,0.0,0.0,0.0,0.0,0.0],"customdata":[0,0,0,0,0,0,0],"hovertemplate":"%{y}<br>DDB vocnet (mostly the hierarchy type): %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#8c959f"},"legendgroup":"DDB vocnet (mostly the hierarchy type)","showlegend":false},{"type":"bar","orientation":"h","name":"GND","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[57.66,29.33,26.21,16.04,86.36,14.81,48.73],"customdata":[2097655,5446948,21905,196832,1554354,313661,43814],"hovertemplate":"%{y}<br>GND: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#72b7b2"},"legendgroup":"GND","showlegend":true,"xaxis":"x2","yaxis":"y2"},{"type":"bar","orientation":"h","name":"AAT","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[4.61,2.03,0.01,38.29,0.81,15.42,1.07],"customdata":[167664,376745,8,469894,14562,326574,966],"hovertemplate":"%{y}<br>AAT: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#f58518"},"legendgroup":"AAT","showlegend":true,"xaxis":"x2","yaxis":"y2"},{"type":"bar","orientation":"h","name":"Wikidata","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.11,0.41,0.01,0.0,0.1,0.0,0.0],"customdata":[3931,75753,11,52,1714,78,0],"hovertemplate":"%{y}<br>Wikidata: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#a05195"},"legendgroup":"Wikidata","showlegend":true,"xaxis":"x2","yaxis":"y2"},{"type":"bar","orientation":"h","name":"filmportal","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.04,0.0,0.0,0.02,0.12,0.0,0.25],"customdata":[1566,0,0,194,2164,0,224],"hovertemplate":"%{y}<br>filmportal: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#54a24b"},"legendgroup":"filmportal","showlegend":true,"xaxis":"x2","yaxis":"y2"},{"type":"bar","orientation":"h","name":"DDB vocnet (mostly the hierarchy type)","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[5.86,51.68,0.0,41.43,0.0,0.49,16.19],"customdata":[213166,9597440,0,508390,0,10409,14556],"hovertemplate":"%{y}<br>DDB vocnet (mostly the hierarchy type): %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#8c959f"},"legendgroup":"DDB vocnet (mostly the hierarchy type)","showlegend":true,"xaxis":"x2","yaxis":"y2"}],"layout":{"paper_bgcolor":"#f6f8fa","plot_bgcolor":"#f6f8fa","font":{"color":"#24292f"},"barmode":"stack","height":420,"margin":{"l":150,"r":20,"t":40,"b":60},"xaxis":{"title":{"text":"Share of the sector's records"},"ticksuffix":" %","range":[0,100],"gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de","domain":[0,0.47]},"yaxis":{"autorange":"reversed","gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"legend":{"orientation":"h","y":-0.2},"hovermode":"closest","xaxis2":{"title":{"text":"Share of the sector's records"},"ticksuffix":" %","range":[0,100],"gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de","domain":[0.53,1],"anchor":"y2"},"yaxis2":{"autorange":"reversed","gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de","anchor":"x2","matches":"y","showticklabels":false},"annotations":[{"text":"dc:type","x":0.235,"y":1.06,"xref":"paper","yref":"paper","showarrow":false,"font":{"size":14}},{"text":"edm:hasType","x":0.765,"y":1.06,"xref":"paper","yref":"paper","showarrow":false,"font":{"size":14}}]}}}
```

**Figure 5.** Authority files that `dc:type` (left) and `edm:hasType` (right) link to, as a share of the sector's records; DDB vocnet in grey.

### Agreement between the two fields

For records with both fields, the chart shows whether the two give the same IRI or concept, different IRIs, or text in at least one of them; text is split into records where the `dc:type` text equals the `edm:hasType` label and records where it does not.
In most sectors, the two fields agree: they share an IRI or a concept, or carry the same text.
The exceptions are the Library, where 22.17 % of the records with both fields carry IRIs in both but none shared (an AAT and a GND IRI for the same idea count as different), and the Archive, where 14.79 % carry different texts.

```lodeon-visualization
{"renderer":"plotly","figure":{"data":[{"type":"bar","orientation":"h","name":"the same IRI or concept in both","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[7.31,6.41,24.19,50.68,78.88,30.21,49.81],"customdata":[208912,1014978,20107,621992,1418781,639251,44780],"hovertemplate":"%{y}<br>the same IRI or concept in both: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#72b7b2"},"legendgroup":"the same IRI or concept in both","showlegend":true},{"type":"bar","orientation":"h","name":"IRIs in both, none shared","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.01,22.17,0.0,2.32,7.46,0.05,0.0],"customdata":[325,3510218,0,28469,134118,1039,0],"hovertemplate":"%{y}<br>IRIs in both, none shared: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#f58518"},"legendgroup":"IRIs in both, none shared","showlegend":true},{"type":"bar","orientation":"h","name":"text in one or both, the same text","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[77.88,64.67,75.6,46.98,13.66,69.74,50.19],"customdata":[2224440,10239209,62830,576479,245716,1475657,45123],"hovertemplate":"%{y}<br>text in one or both, the same text: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#a05195"},"legendgroup":"text in one or both, the same text","showlegend":true},{"type":"bar","orientation":"h","name":"text in one or both, a different text","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[14.79,6.75,0.21,0.02,0.0,0.0,0.0],"customdata":[422511,1069372,173,259,82,3,0],"hovertemplate":"%{y}<br>text in one or both, a different text: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#e45756"},"legendgroup":"text in one or both, a different text","showlegend":true}],"layout":{"paper_bgcolor":"#f6f8fa","plot_bgcolor":"#f6f8fa","font":{"color":"#24292f"},"barmode":"stack","height":420,"margin":{"l":150,"r":20,"t":20,"b":60},"xaxis":{"title":{"text":"Share of the sector's records with both fields"},"ticksuffix":" %","range":[0,100],"gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"yaxis":{"autorange":"reversed","gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"legend":{"orientation":"h","y":-0.2},"hovermode":"closest"}}}
```

**Figure 6.** Agreement between `dc:type` and `edm:hasType` in the records with both fields.

## 5. Type fields in GEMEA

graph/ddbedm keeps all four fields as DDB delivers them, with malformed IRIs encoded.
graph/mocho reads them to give each object a class in [MOCHO](https://ise-fizkarlsruhe.github.io/mocho), and keeps the media type, the hierarchy type and the linked `edm:hasType` values as IRIs.

In GEMEA v2.0, the class comes from the fields filled most reliably per sector:

- **Sector and media type** select the rule that applies to a record.
- **The hierarchy type** decides it in the Archive and the Library, and for text records in Research and Other, the sectors where §3 shows it is filled.
- **`dc:type`** is read for one decision only: whether an audio record in Monument Preservation, Research, the Media Library or Other is music.
- **Where no rule gives a class**, the object is a `mocho:Manifestation`. This holds for the images of Monument Preservation, the Media Library and the Museum, and for all Museum records except videos.

`dc:type` does not otherwise decide a class, because in most sectors it holds each provider's own cataloguing terms as free text (§4), and these terms differ from provider to provider.
How each DDB field maps to MOCHO is described in [DDB-EDM to MOCHO Alignment](/mocho-alignment).
