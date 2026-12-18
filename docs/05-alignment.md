---
title: "DDB-EDM to MOCHO Alignment"
nav_order: 30
---
# DDB-EDM to MOCHO Alignment

graph/mocho holds the DDB records aligned to [MOCHO](https://ise-fizkarlsruhe.github.io/mocho), the Middle Ontology for Cultural Heritage Objects.
The alignment reads a few DDB fields to decide how each record is represented, above all which class it gets.
The DDB metadata schema defines these fields; how often they are filled, which values they take and whether they mean the same in every sector shows only in the data.
These questions were therefore answered on the data first, before any alignment rule was written.

## 1. Source

The analysis covers the 27,526,560 records of the DDB export that GEMEA is built from.
They are extracted into one Parquet table per sector; [DDB-EDM](/ddb-edm/) shows how one record is connected.

| Sector | Records |
|---|---:|
| Archive | 3,638,021 |
| Library | 18,570,245 |
| Monument Preservation | 83,572 |
| Research | 1,227,252 |
| Media Library | 1,799,838 |
| Museum | 2,117,728 |
| Other | 89,904 |
| **Total** | **27,526,560** |

## 2. Findings of the corpus analysis

Three findings shaped the alignment.
Each is set out with charts in [Types in DDB-EDM](/ddb-edm/types).

1. **Sectors use different fields.** 21.39 % of the records have no hierarchy type, and Monument Preservation, the Media Library and the Museum do not use it. A rule that types objects by hierarchy type would therefore leave every museum object untyped.
2. **The same field uses different vocabularies in different sectors.** Where the hierarchy type is filled, the Archive uses archival levels (83.24 % of its records are a File), while the Library spreads over 27 bibliographic types, such as Issue, Article and Chapter. One rule for both sectors would mix archival arrangement with bibliographic parts.
3. **Authority links depend on the field and the sector.** `dc:type` carries an authority URI for 5.75 % of the Archive's records but 86.34 % of the Media Library's, and the Museum uses 48,484 distinct `dc:type` texts. `edm:hasType`, which holds the same information as a concept, is linked far more often: in the Archive, 61.81 % of the records carry an IRI of an outside vocabulary there (67.67 % with the DDB's own vocnet).

## 3. Consequences for the alignment

The findings fix which field each alignment decision may rely on:

1. **Media type** is filled for all but 66 records and draws on the same six values in every sector; with the sector, it selects the class rule for each record.
2. **Hierarchy type** decides the class only where it is filled: in the Archive and the Library, and for text records in Research and Other.
3. **`dc:type`** is not used to choose a class, because in most sectors it holds each provider's own terms as free text; it is read only to tell music from other audio records in Monument Preservation, Research, the Media Library and Other.
4. **`edm:hasType`** is kept in graph/mocho with its concept IRIs (authority or DDB-internal), so that queries can use the linked concepts.

Languages and dates across sectors are analysed in [Languages and Dates Across Sectors](/ddb-edm/languages-and-dates).
