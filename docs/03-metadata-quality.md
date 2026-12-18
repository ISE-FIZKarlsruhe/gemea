---
title: "Metadata Quality"
nav_order: 50
---
# Metadata Quality

GEMEA turns DDB cortex records into Linked Data in three pipeline steps, and each step can repair, keep or expose a defect in the metadata it receives.
This page describes the defects found in the DDB source, at which pipeline step they matter, how they are counted, and what GEMEA v2.0 does about them.
The defect tables, with one example record per defect, are on the [Defect Inventory](/08-quality-inventory) page.

The defects are classified with the Linked Data quality dimensions of Zaveri et al. [4]: 18 dimensions in four categories, accessibility, intrinsic, contextual and representation (Figure 1).
The defects found so far fall into seven of them, framed in colour: interpretability, interoperability, syntactic validity, semantic accuracy, consistency, conciseness and completeness.
The dimensions are not ordered by pipeline step; the step is assigned per defect (§1).

![The 18 Linked Data quality dimensions of Zaveri et al. in four categories; the seven with a defect on this page are framed in colour](/images/zaveri-dimensions.svg)

**Figure 1.** The 18 Linked Data quality dimensions in four categories, after Zaveri et al. [4], Fig. 2 (p. 84). A line joins two related dimensions; * marks the dimensions specific to Linked Data.

## 1. Quality per pipeline step

| **Pipeline step** | **From → to** | **What the step makes possible** |
|---|---|---|
| 1 | cortex record → DDB-EDM | a value is present and readable |
| 2 | DDB-EDM → MOCHO (graph/mocho) | a value is usable: typed, normalised, linked to its node |
| 3 | graph/mocho → GND and Works | a value is linked to an authority or a Work |

Each defect is assigned to the pipeline step at which it first stops a value from being present, usable or linked.
The assignment is the one of release v2026.12.18 and may change in later releases.
The same measure is taken on a step's input and on its output, as a share of records.

Knowledge graph research calls for evaluating "the quality of each step of the construction pipeline" and notes that "the complex interaction of the pipeline tasks is not well researched yet" [1] (pp. 11, 42).
In cultural heritage, Király measures one dimension (multilinguality) on the provider's and on the enriched part of the same Europeana records, 19.6 % against 63.0 % [2] (Tab. 2.4, p. 28), and Europeana's Task Force on Metadata Quality describes a record passing "around 25 processes" on its way from the provider, with metadata loss in transformation "possible and common" [3] (pp. 10–12).
Measuring the same records through three steps, as a share of records at each, is GEMEA's own frame.

## 2. Two kinds of defects

- **Defects in values** (`CORTEX-NN`): a single value in the cortex record is wrong or unusable, for example a GND prefix with no identifier after it.
- **Defects in connections** (`DDBEDM-NN`): a link between the nodes of a DDB-EDM record is missing or points nowhere, for example an event whose time span has no node.

Most defects carry a metric from the survey of Linked Data quality by Zaveri et al. [4], which groups its metrics into dimensions.
Zaveri et al. name most metrics after the ideal case, for example "no inaccurate values" or "usage of unambiguous annotations/labels"; GEMEA's labels name the defect that the metric detects, for example `SA2 inaccurate values` or `CN3 ambiguous annotations`.
Some mappings are adaptations, marked as such in the inventory, because the survey covers neither links inside one record nor key names in a serialisation.

## 3. Counting method

The whole DDB corpus, 27,526,560 records in seven sectors, was extracted once from the cortex records into Parquet tables: one row per record, one row per EDM property value, and one row per field of the portal view and the other non-EDM parts.
Every count is a saved DuckDB SQL query over these tables, written to a dated CSV; no number is typed by hand.
Each value row records how its value is encoded: as text, as a URI or internal identifier with a node in the record, as a URI without a node, or as an identifier with no node anywhere in the record.
Many defects in connections reduce to counting rows of one encoding for one property.

A query is first run on the Goethe-Faust subset (115,432 records), where its result can be checked against the records by hand, and then on the full corpus.
Zaveri et al. count triples, properties or instances; GEMEA counts records, which answers how many records a defect reaches.
Both measures are valid, but they differ in unit, so GEMEA's shares cannot be compared with metric values reported in the survey.

## 4. Defects in values

| **Defect** | **Zaveri metric** | **Pipeline step** | **GEMEA v2.0** |
|---|---|---|---|
| `CORTEX-03 dcTermSubject typo` | `CN1 redundant attributes` | 1 | the misspelt key is skipped |
| `CORTEX-05 concatenated URIs` | `SV1 syntax errors` | 1 | values holding several URIs are split |
| `CORTEX-07 GND prefix without ID` | `SV2 syntactically inaccurate values` (loose fit) | 3 | the bare prefix is never used as an agent link; the agent is taken from the record's event participant with the same name, otherwise the name stays text |
| `CORTEX-08 space in URI` | `SV1 syntax errors` | 1 | a URI broken by a blank is repaired by fixed rules; the broken rest is no longer written |
| `CORTEX-12 GND http and https` | `CN2 redundant objects` (adapted) | 3 | every GND IRI is written in one form, `https://d-nb.info/gnd/` |
| `CORTEX-18 LIDO alias type URIs` | no metric; `IO1 re-use of existing terms` and `IO2 re-use of existing vocabularies` pass | 1 | both URI forms map to the same event type |
| `CORTEX-20 repeated value in one literal` | `SV2 syntactically inaccurate values` (adapted) | 1 | stays in the source |
| `CORTEX-21 event type lost` | `SA3 inaccurate annotations, labellings or classifications` (classification) | 1 | the event label shown in the portal becomes the event type where it matches exactly |
| `CORTEX-22 century offset in time-span` | `SA2 inaccurate values` | 1 | kept as delivered and reported by a validation shape |
| `CORTEX-24 day-count index dates` | `IN2 inappropriate notation` (by analogy) | 1 | stays in the source: portal index values, not RDF |
| `CORTEX-25 internal IDs instead of URIs` | `IN1 no globally unique identifiers` | 1 | internal identifiers become GEMEA IRIs |

Only the main metric is shown; the inventory gives a second where one applies.

Two examples show the scale:

- `CORTEX-07 GND prefix without ID`: 32,590 records hold a GND prefix with no identifier after it, or with a blank before the identifier.
- `CORTEX-22 century offset in time-span`: in 1,474 records the time span does not match the century that the `dcterms:created` text names: 1,007 lie in the next century and 467 in the wrong part of the right century.
  1,454 of them come from three providers, and the provider's own LIDO already carries the offset in the two source records checked.

## 5. Defects in connections

| **Defect** | **Zaveri metric** | **Pipeline step** | **GEMEA v2.0** |
|---|---|---|---|
| `DDBEDM-06 hasMet event tokens` (a record points to an event that has no node) | `CS9 domain/range type violations` | 2 | not handled in v2.0: the link is kept as delivered |
| `DDBEDM-10 unlinked Events` (an event node that the object does not point to) | `CM2 missing property values` | 2 | not handled in v2.0: the events are kept, but the object does not point to them |
| `DDBEDM-14 parallel paths` | `CN1 redundant attributes` | 2 | the value text is kept with the linked resource |
| `DDBEDM-16 location ID without node` | `CS9 domain/range type violations` (adapted) | not assigned | no current location is written for a missing node |
| `DDBEDM-17 time-span link without node` | `CS9 domain/range type violations` (adapted) | not assigned | graph/mocho links the object to each time span that exists; links to a missing span are dropped and counted |
| `DDBEDM-19 dc:relation as text` | `SA4 misused properties` | 2 | stays in the source: not in the data GEMEA reads |
| `DDBEDM-23 building history missing in EDM` | `CM3 missing real-world objects` | 1 | stays in the source: only in the provider's DenkXweb |
| `DDBEDM-26 event IDs shared across records` | `CN3 ambiguous annotations` | 1 | events are scoped per record |
| `DDBEDM-27 unlinked Agents` | `CM2 missing property values` | 2 | not handled in v2.0 |
| `DDBEDM-29 isPartOf as text` | `CS3 datatype vs. object property misuse` (adapted) | 1 | graph/mocho writes part-whole links only to IRIs |

Three examples show the scale:

- `DDBEDM-16 location ID without node`: 353,605 records point to a current location that has no node, in the Archive, Library, Research, Museum and Other sectors.
- `DDBEDM-17 time-span link without node`: 359,426 of 21,668,670 event time-span links (1.66 %) point to no node, in 290,133 records.
- `DDBEDM-27 unlinked Agents`: in the Museum sector, 1,597,536 of the 2,020,489 records in mapping version 4 (79.07 %) have Agent nodes that nothing in the record links to.

<a id="frequencies"></a>
## 6. Frequencies per defect and sector

The table gives, for each value defect with a corpus count, the share of records in each sector that the defect reaches, in the DDB source as extracted on 25 November 2026 (count of 30 November 2026).

| **Defect** | **Archive** | **Library** | **Monument Preservation** | **Research** | **Media Library** | **Museum** | **Other** | **All sectors** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `CORTEX-05 concatenated URIs` | 1.01 % | 0.39 % | 21.59 % | 14.29 % | 0.03 % | 2.45 % | 0.24 % | 1.29 % |
| `CORTEX-18 LIDO alias type URIs` | 5.86 % | 70.44 % | 0.00 % | 41.35 % | 0.00 % | 0.49 % | 16.19 % | 50.23 % |
| `CORTEX-21 event type lost` | 0.21 % | 0.15 % | 24.25 % | 2.96 % | 0.00 % | 10.11 % | 0.97 % | 1.11 % |
| `CORTEX-22 century offset in time-span` | 0.00 % | 0.00 % | 1.00 % | 0.06 % | 0.00 % | 0.01 % | 0.00 % | 0.01 % |
| `CORTEX-24 day-count index dates` | 66.79 % | 94.52 % | 46.43 % | 82.71 % | 66.75 % | 78.37 % | 62.59 % | 87.02 % |
| `CORTEX-25 internal IDs instead of URIs` | 100.00 % | 99.26 % | 100.00 % | 99.99 % | 100.00 % | 100.00 % | 100.00 % | 99.50 % |

- Sector sizes range from 83,572 records (Monument Preservation) to 18,570,245 (Library), so a small share of the Library can hold more records than a large share of Monument Preservation.
- `CORTEX-21 event type lost` is a lower bound: a record counts only if all its events lost their type.
- `CORTEX-22 century offset in time-span` is counted here on either date text, the creation date or the date shown in the portal (1,931 records in all); on the creation date alone, the field GEMEA reads, it is 1,474 records (§4), none of them in the Library or the Museum. Of the records whose date text names a single century and whose time span has a start year, the share is 44.84 % in Monument Preservation and 12.53 % in the Museum.
- A share of 0.00 % may still hold a few records.

The same shares for the defects in connections, and the measure taken on the input and the output of each pipeline step, will be added to this section.

## 7. Repairs in GEMEA v2.0 and defects left in the source

The counts above describe the DDB source as extracted on 25 November 2026, before any GEMEA repair.
GEMEA v2.0 repairs a defect where the information needed is in the record: it splits concatenated URIs, repairs URIs broken by a blank, writes one form of each GND IRI, gives internal identifiers global IRIs, and scopes events to their record.
Eight of the defects on this page stay in the source, because the information is missing, sits outside the data GEMEA reads, or cannot be told apart from a genuine value: `CORTEX-20 repeated value in one literal`, `CORTEX-22 century offset in time-span`, `CORTEX-24 day-count index dates`, `DDBEDM-06 hasMet event tokens`, `DDBEDM-10 unlinked Events`, `DDBEDM-19 dc:relation as text`, `DDBEDM-23 building history missing in EDM` and `DDBEDM-27 unlinked Agents`.
These defects can be fixed at the DDB or by the provider, and the inventory is meant to inform that work.

## 8. Limits

- Defects whose status in the inventory is "to confirm" are not on this page.
- Several metric mappings are adaptations: Zaveri et al. assess datasets, not links inside one record.
- Validation shapes (SHACL) exist for most defects, but so far they have run only on the Goethe-Faust subset; corpus-wide results will follow the release.
- Name matching in the queries is approximate (lower case, trimmed).
- In the Archive sector, each record repeats the nodes of the records above it, so counts per record include copies.
- The Goethe-Faust subset comes from the DDB API and differs in places from the full sector dump; some defects therefore show different counts in the subset.

## 9. References

[1] Hofer, M., Obraczka, D., Saeedi, A., Köpcke, H., Rahm, E.: Construction of knowledge graphs: Current state and challenges. Information 15(8), 509 (2024). [https://www.mdpi.com/2078-2489/15/8/509](https://www.mdpi.com/2078-2489/15/8/509)

[2] Király, P.: Measuring Metadata Quality. Doctoral thesis, Georg-August-Universität Göttingen (2019). [https://ediss.uni-goettingen.de/handle/21.11130/00-1735-0000-0003-C17C-8](https://ediss.uni-goettingen.de/handle/21.11130/00-1735-0000-0003-C17C-8)

[3] Dangerfield, M.-C., Kalshoven, L.: Report and Recommendations from the Task Force on Metadata Quality. Europeana Foundation (2015). [https://pro.europeana.eu/files/Europeana_Professional/Europeana_Network/metadata-quality-report.pdf](https://pro.europeana.eu/files/Europeana_Professional/Europeana_Network/metadata-quality-report.pdf)

[4] Zaveri, A., Rula, A., Maurino, A., Pietrobon, R., Lehmann, J., Auer, S.: Quality assessment for Linked Data: A survey. Semantic Web 7(1), 63–93 (2016). [https://doi.org/10.3233/SW-150175](https://doi.org/10.3233/SW-150175)
