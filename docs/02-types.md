---
title: "Types in DDB and GEMEA"
nav_order: 30
---
# Types in DDB and GEMEA

A DDB record says what kind of object it describes in four different fields: the media type, the hierarchy type, `dc:type` and `edm:hasType`.
They answer different questions, use different vocabularies, and each of the seven DDB sectors fills them in its own way, following its own cataloguing practice.
This page shows what each field holds, and how GEMEA uses them: graph/ddbedm keeps all four as DDB delivers them, and graph/mocho derives a class for each object from them.

All counts are for the 27,526,560 DDB records in GEMEA v2.0. Hover over a chart to see the numbers.

## 1. Four type fields

| Field | What it says | Values | In graph/ddbedm | In graph/mocho |
|---|---|---|---|---|
| Media type | the form of the digital copy: Image, Text, Audio, Video, 3D Model, or no digital copy | DDB's media type vocabulary, 6 values | `edm:type` literal, such as `"IMAGE"` | `mocho:mediaType`, an IRI of the vocabulary |
| Hierarchy type | the object's place in a structure: an issue of a journal, a chapter, an archival file | DDB's hierarchy type vocabulary, 31 values in GEMEA | `ddb:hierarchyType` literal code | `mocho:hierarchyType`, an IRI of the vocabulary |
| `dc:type` | the kind of object in the provider's terms, such as "Fotografie" or "Sachakte" | free text, or the IRI of an authority concept | `dc:type` | not written; it stays in graph/ddbedm |
| `edm:hasType` | the same as `dc:type`, as a concept | an authority IRI, or a concept described only in the record | `edm:hasType` | `edm:hasType`, IRI values only |

graph/mocho adds a fifth: the object's class (`rdf:type`), which GEMEA derives from the sector, the media type and the hierarchy type ([§5](#5-how-gemea-uses-the-type-fields)).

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

## 3. Hierarchy type: two vocabularies in two sectors

The hierarchy type is used in four of the seven sectors.
5,888,550 records (21.39 %) have none, and three sectors do not use it:

| Sector | Records without a hierarchy type |
|---|---:|
| Archive | 6.35 % |
| Library | 4.65 % |
| Monument Preservation | 100 % |
| Research | 58.49 % |
| Media Library | 100 % |
| Museum | 100 % |
| Other | 83.81 % |

Where it is filled, the Archive and the Library use different parts of the vocabulary:

- **Archive:** archival levels. 83.24 % of the records are a File, 4.56 % a Part and 4.20 % an Issue; the rest are rare.
- **Library:** bibliographic parts, spread over 27 types: Issue (30.27 %), Article (16.68 %), Chapter (14.35 %), Monograph (13.01 %), Section (12.10 %).
- **Research and Other:** a few bibliographic types, mostly Section (28.70 % and 12.55 %).

So the hierarchy type can type objects mainly in the Archive and the Library, and for part of the records in Research and Other; in the Archive it mostly separates files from everything else.

### Hierarchy type per sector

The chart shows the six most frequent hierarchy types of the corpus by name and groups the others.

```lodeon-visualization
{"renderer":"plotly","figure":{"data":[{"type":"bar","orientation":"h","name":"Issue","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[4.2,30.27,0.0,0.63,0.0,0.0,0.0],"customdata":[152722,5620537,0,7713,0,0,0],"hovertemplate":"%{y}<br>Issue: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#72b7b2"}},{"type":"bar","orientation":"h","name":"Article","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.0,16.68,0.0,0.0,0.0,0.0,0.0],"customdata":[0,3098229,0,1,0,0,0],"hovertemplate":"%{y}<br>Article: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#f58518"}},{"type":"bar","orientation":"h","name":"File","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[83.24,0.0,0.0,0.12,0.0,0.0,0.0],"customdata":[3028126,0,0,1469,0,0,0],"hovertemplate":"%{y}<br>File: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#e45756"}},{"type":"bar","orientation":"h","name":"Chapter","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.32,14.35,0.0,3.88,0.0,0.0,0.0],"customdata":[11497,2664050,0,47671,0,0,0],"hovertemplate":"%{y}<br>Chapter: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#a05195"}},{"type":"bar","orientation":"h","name":"Section","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.02,12.1,0.0,28.7,0.0,0.0,12.55],"customdata":[676,2246940,0,352274,0,0,11283],"hovertemplate":"%{y}<br>Section: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#54a24b"}},{"type":"bar","orientation":"h","name":"Monograph","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[0.04,13.01,0.0,0.54,0.0,0.0,2.93],"customdata":[1428,2416560,0,6610,0,0,2631],"hovertemplate":"%{y}<br>Monograph: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#57606a"}},{"type":"bar","orientation":"h","name":"Other types","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[5.85,8.94,0.0,7.64,0.0,0.0,0.71],"customdata":[212696,1660528,0,93727,0,0,642],"hovertemplate":"%{y}<br>Other types: %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#8c959f"}},{"type":"bar","orientation":"h","name":"(none)","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[6.35,4.65,100.0,58.49,100.0,100.0,83.81],"customdata":[230876,863401,83572,717787,1799838,2117728,75348],"hovertemplate":"%{y}<br>(none): %{x:.2f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#d0d7de"}}],"layout":{"paper_bgcolor":"#f6f8fa","plot_bgcolor":"#f6f8fa","font":{"color":"#24292f"},"barmode":"stack","height":420,"margin":{"l":150,"r":20,"t":20,"b":60},"xaxis":{"title":{"text":"Share of the sector's records"},"ticksuffix":" %","range":[0,100],"gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"yaxis":{"autorange":"reversed","gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"legend":{"orientation":"h","y":-0.2},"hovermode":"closest"}}}
```

## 4. `dc:type` and `edm:hasType`: the provider's own types

`dc:type` and `edm:hasType` carry the kind of object in the provider's own terms, as text, as an authority IRI, or both.
Nearly every record outside the Library and the Archive has both fields.
Two things set them apart:

- **`edm:hasType` is linked far more often.** In every sector, more records carry an authority IRI in `edm:hasType` than in `dc:type`. In the Archive the gap is widest: 5.75 % of the records have a `dc:type` URI, 67.7 % an `edm:hasType` IRI.
- **`dc:type` text is most detailed in the Museum.** Museum records use 48,484 distinct `dc:type` texts, about eleven times as many as the next sector, the Media Library (4,349).

| Sector | Records with `dc:type` | `dc:type` with a URI | Distinct `dc:type` texts | `edm:hasType` with an external IRI |
|---|---:|---:|---:|---:|
| Archive | 79.16 % | 5.75 % | 582 | 67.7 % |
| Library | 85.95 % | 24.97 % | 2,724 | 83.4 % |
| Monument Preservation | 100 % | 24.06 % | 2,105 | 26.2 % |
| Research | 100 % | 53.00 % | 2,300 | 94.7 % |
| Media Library | 100 % | 86.34 % | 4,349 | 87.4 % |
| Museum | 99.97 % | 30.24 % | 48,484 | 30.7 % |
| Other | 100 % | 49.81 % | 673 | 66.2 % |

### Type fields linked to an authority

```lodeon-visualization
{"renderer":"plotly","figure":{"data":[{"type":"bar","orientation":"h","name":"dc:type with a URI","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[5.75,24.97,24.06,53.0,86.34,30.24,49.81],"customdata":[209237,4637723,20107,650461,1553893,640313,44780],"hovertemplate":"%{y}<br>dc:type with a URI: %{x:.1f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#f58518"}},{"type":"bar","orientation":"h","name":"edm:hasType with an external IRI","y":["Archive","Library","Monument Preservation","Research","Media Library","Museum","Other"],"x":[67.7,83.4,26.2,94.7,87.4,30.7,66.2],"customdata":[2461858,15481071,21921,1162123,1572791,650719,59560],"hovertemplate":"%{y}<br>edm:hasType with an external IRI: %{x:.1f} % (%{customdata:,} records)<extra></extra>","marker":{"color":"#72b7b2"}}],"layout":{"paper_bgcolor":"#f6f8fa","plot_bgcolor":"#f6f8fa","font":{"color":"#24292f"},"barmode":"group","height":420,"margin":{"l":150,"r":20,"t":20,"b":60},"xaxis":{"title":{"text":"Share of the sector's records"},"ticksuffix":" %","range":[0,100],"gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"yaxis":{"autorange":"reversed","gridcolor":"rgba(136, 136, 136, 0.3)","linecolor":"#d0d7de"},"legend":{"orientation":"h","y":-0.2},"hovermode":"closest"}}}
```

## 5. How GEMEA uses the type fields

graph/ddbedm keeps all four fields as DDB delivers them.
graph/mocho reads them to give each object a class in [MOCHO](https://ise-fizkarlsruhe.github.io/mocho), and keeps the media type, the hierarchy type and the linked `edm:hasType` values as IRIs.

In GEMEA v2.0, the class comes from the fields filled most reliably per sector:

- **Sector and media type** select the rule that applies to a record.
- **The hierarchy type** decides it in the Archive and the Library, and for text records in Research and Other, the sectors where §3 shows it is filled.
- **`dc:type`** is read for one decision only: whether an audio record in Monument Preservation, Research, the Media Library or Other is music.
- **Where no rule gives a class**, the object is a `mocho:Manifestation`. This holds for the images of Monument Preservation, the Media Library and the Museum, and for all Museum records except videos.

`dc:type` does not otherwise decide a class, because in most sectors it holds each provider's own cataloguing terms as free text (§4), and these terms differ from provider to provider.
How each DDB field maps to MOCHO is described in [Aligning DDB Metadata to MOCHO](/05-alignment).
