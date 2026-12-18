---
title: "Data quality inventory"
nav_order: 80
---
# Data quality inventory

GEMEA keeps an inventory of the quality problems found in the DDB data it transforms: 15 problems with wrong values in the DDB records (`CORTEX-NN`) and 14 problems with how the records' nodes are connected in DDB-EDM (`DDBEDM-NN`).
Each row names the problem, the pipeline step where it arises where one applies, and the closest metric of the Linked Data quality survey by Zaveri et al. (2016) where one fits; most rows give an example record.

The pipeline steps are: 1 = the DDB export of a record (cortex) to DDB-EDM, 2 = DDB-EDM to MOCHO, 3 = the links to the GND.
The SHACL shapes in `quality/shacl/` of the repository check 25 of these rows, one shape per row; `DDBEDM-26` to `DDBEDM-29` have no shape yet.

The full rows, with type, component, second metric and a description of each problem, are in two CSV files in `quality/inventory/` of the repository, versioned with each release:

- [cortex-inventory.csv](https://github.com/ISE-FIZKarlsruhe/gemea/blob/main/quality/inventory/cortex-inventory.csv)
- [structural-inventory.csv](https://github.com/ISE-FIZKarlsruhe/gemea/blob/main/quality/inventory/structural-inventory.csv)

## 1. Wrong values (`CORTEX-NN`)

| **ID** | **Label** | **Summary** | **Example Record** | **Step** | **Zaveri Metric** |
|---|---|---|---|---|---|
| `CORTEX-01` | occuredAt typo | Event time property spelt edm:occuredAt instead of edm:occurredAt |  | 1 | IN3 undefined classes and properties |
| `CORTEX-03` | dcTermSubject typo | Typo key dcTermSubject duplicates dcTermsSubject on ProvidedCHO |  | 1 | CN1 redundant attributes |
| `CORTEX-05` | concatenated URIs | One resource value holds several URIs |  | 1 | SV1 syntax errors |
| `CORTEX-07` | GND prefix without ID | Creator resource is a GND prefix without an ID | [4PWICIFS…](https://www.deutsche-digitale-bibliothek.de/item/4PWICIFSFUMFNXTEVYU7PUDS65LIRXZQ) | 3 | SV2 syntactically inaccurate values (loose fit) |
| `CORTEX-08` | space in URI | URI value contains a space | [F3VJO6QI…](https://www.deutsche-digitale-bibliothek.de/item/F3VJO6QILRI2YQ3WMZQBM6HXIIXERDQE) | 1 | SV1 syntax errors |
| `CORTEX-09` | dcPublisher key | dc:publisher has two JSON key names, dcPublisher (EDM block) and publisher (ddbObject), while dc:creator and dc:contributor have no prefix |  |  | unmapped (outside Linked Data quality: JSON key naming; CN1 redundant attributes by analogy only) |
| `CORTEX-11` | identifier holds URL | dc:identifier holds URLs of other resources next to the object identifier | [2223NQMW…](https://www.deutsche-digitale-bibliothek.de/item/2223NQMWC7DNLEZC64FABTLPU7AQJ7IW) |  | SA4 misused properties (adapted) |
| `CORTEX-12` | GND http and https | GND URIs occur with both http and https |  | 3 | CN2 redundant objects (adapted) |
| `CORTEX-13` | fused agent label | Agent prefLabel fuses several fields into one string | [F3VJO6QI…](https://www.deutsche-digitale-bibliothek.de/item/F3VJO6QILRI2YQ3WMZQBM6HXIIXERDQE) |  | SA3 inaccurate annotations, labellings or classifications (labelling, fn. 15) |
| `CORTEX-18` | LIDO alias type URIs | Event type given as a LIDO alias URI (eventType/publication, eventType/creation) next to the concept URI (lido00228, lido00012) for the same concept |  | 1 | Interoperability (Def. 16, p. 82), no metric: IO1 term reuse and IO2 vocabulary reuse (p. 82) both pass |
| `CORTEX-20` | repeated value in one literal | one literal holds the same value several times (e.g. one rights holder three times in dc:rights) | [P5QFMJZ3…](https://www.deutsche-digitale-bibliothek.de/item/P5QFMJZ33ZZ2NSSRBAH2LJOCHXRN6PCW) | 1 | no exact metric; adapted: CN2 redundant objects (redundancy inside one value) or SV2 syntactically inaccurate values (one value per literal) (to confirm) |
| `CORTEX-21` | event type lost | Event type given as lido00003 Unknown event although the provider typed the event (portal shows Herstellung, Fund, Auftrag) | [ASVJMB4F…](https://www.deutsche-digitale-bibliothek.de/item/ASVJMB4F343CRM2O4JSZU3LQZUQLCIFM) | 1 | SA3 inaccurate annotations, labellings or classifications (classification, fn. 16) |
| `CORTEX-22` | century offset in time-span | Time-span does not match the century the date text names: 'Anfang des 18. Jahrhunderts' delivered as 1800-1825 (next century) or 1775-1799 (end of the century) | [4VTG3ZUJ…](https://www.deutsche-digitale-bibliothek.de/item/4VTG3ZUJA47JC4BPK6BFIV24FCBI27H6) | 1 | SA2 inaccurate values (ii) |
| `CORTEX-24` | day-count index dates | Portal index dates (view begin_time, end_time) are day counts such as 643194 instead of readable dates | [ASVJMB4F…](https://www.deutsche-digitale-bibliothek.de/item/ASVJMB4F343CRM2O4JSZU3LQZUQLCIFM) | 1 | IN2 inappropriate notation (by analogy: a portal view field, not RDF) |
| `CORTEX-25` | internal IDs instead of URIs | Nodes of edm.RDF other than the ProvidedCHO are identified by bare hash IDs or tokens, not URIs, and links point to them by those IDs | [PDGYVKM2…](https://www.deutsche-digitale-bibliothek.de/item/PDGYVKM2ILW5475GDPUDW5ABOMPOTJNR) | 1 | IN1 no globally unique identifiers |

## 2. Connections in DDB-EDM (`DDBEDM-NN`)

| **ID** | **Label** | **Summary** | **Example Record** | **Step** | **Zaveri Metric** |
|---|---|---|---|---|---|
| `DDBEDM-02` | string-typed links | Agent→Event and Event→TimeSpan links carry string values instead of URIs |  |  | unmapped (no metric: covered by CORTEX-25 internal IDs instead of URIs and DDBEDM-17 time-span link without node) |
| `DDBEDM-04` | literal-only agent context | Agent placeOfBirth / placeOfDeath / professionOrOccupation only as literals |  | 2 | unmapped (CM4 missing interlinks too weak; CM2 missing property values if a source GND URI is lost) |
| `DDBEDM-06` | hasMet event tokens | ProvidedCHO.hasMet holds event tokens with no Event node | [23KUA5NV…](https://www.deutsche-digitale-bibliothek.de/item/23KUA5NVHEDNAAG277H7UQJ4NTADQ5SN) | 2 | CS9 domain/range type violations |
| `DDBEDM-10` | unlinked Events | Event nodes that no ProvidedCHO.hasMet points to |  | 2 | CM2 missing property values (i) |
| `DDBEDM-14` | parallel paths | Several paths lead from the object to the same Agent, Place or Concept | [RVCQRS73…](https://www.deutsche-digitale-bibliothek.de/item/RVCQRS73KQAJQAJ2AQY62LS6BFGYUYXJ) | 2 | CN1 redundant attributes |
| `DDBEDM-15` | one agent several nodes | One agent is described by several Agent nodes in one record | [J5CXT42Z…](https://www.deutsche-digitale-bibliothek.de/item/J5CXT42Z375TBZRA4PKVJZTL3ZNS275J) | 3 | CN2 redundant objects |
| `DDBEDM-16` | location ID without node | currentLocation holds an ID with no Place node in the record | [243AAF5L…](https://www.deutsche-digitale-bibliothek.de/item/243AAF5LBQ34A3FYZB23ZKVT3N5RKSCO) |  | CS9 domain/range type violations (adapted) |
| `DDBEDM-17` | time-span link without node | Event→TimeSpan link (occuredAt) points to no edm:TimeSpan node in the record | [2CGTINFU…](https://www.deutsche-digitale-bibliothek.de/item/2CGTINFUIGBC6YSTR5OFHG44GCSDII4X) |  | CS9 domain/range type violations (adapted) |
| `DDBEDM-19` | dc:relation as text | dc:relation holds text (citations, notes) instead of a link to the related resource | [P5QFMJZ3…](https://www.deutsche-digitale-bibliothek.de/item/P5QFMJZ33ZZ2NSSRBAH2LJOCHXRN6PCW) | 2 | CS3 datatype vs. object property misuse (adapted, to confirm) |
| `DDBEDM-23` | building history missing in EDM | Building history in the portal but not in DDB-EDM: DenkXweb events missing or untyped |  | 1 | CM3 missing real-world objects |
| `DDBEDM-26` | event IDs shared across records | One cortex event ID is used by many records whose events differ (place, date, participants); a consumer that mints the ID as a global IRI merges them | [J6BYD3ZW…](https://www.deutsche-digitale-bibliothek.de/item/J6BYD3ZW7KXXDPJXIVJD4N326GK7ZHHG) | 1 | CN3 ambiguous annotations |
| `DDBEDM-27` | unlinked Agents | Agent nodes that nothing in the record links to (no incoming link, no wasPresentAt) | [HYKLS7O6…](https://www.deutsche-digitale-bibliothek.de/item/HYKLS7O6W2IDX6GE6VTVDXBPNEY3H4NI) | 2 | CM2 missing property values (i) |
| `DDBEDM-28` | entity IDs shared across records | One cortex Agent, Place, Concept or TimeSpan ID is used by several records whose descriptions of it differ |  | 1 | CN3 ambiguous annotations |
| `DDBEDM-29` | isPartOf as text | ProvidedCHO isPartOf holds a collection or series name as text instead of a link to the parent record | [5I6QANJ6…](https://www.deutsche-digitale-bibliothek.de/item/5I6QANJ6N2Y3EEW6NXCGGMTNIVCZFTM3) | 1 | CS3 datatype vs. object property misuse (adapted, to confirm) |

## 3. Reference

Zaveri, A., Rula, A., Maurino, A., Pietrobon, R., Lehmann, J., Auer, S.: Quality assessment for Linked Data: A survey. A systematic literature review and conceptual framework. Semantic Web 7(1), 63–93 (2016). https://doi.org/10.3233/SW-150175
