---
title: "Competency Questions"
nav_order: 70
---
# Competency Questions

Competency questions (CQs) state what a knowledge graph should be able to answer.
This page explains where GEMEA's CQs come from, how the set was pruned, how many remain, and shows sample CQs run live on the SPARQL endpoint.

## 1. Sources

GEMEA's CQs come from four sources.
Two are independent of GEMEA; the other two are the research group's own earlier CQ sets.

| Source | What it supplies | CQs taken in | Independent of GEMEA |
|---|---|---|---|
| Europeana user requests [[1]](#ref-1) | search requests by Europeana users, with the authors' facet labels; reworded as CQ templates | 20 | yes |
| ArCo, the Italian cultural heritage knowledge graph [[2]](#ref-2), [[3]](#ref-3) | the released CQ set of ArCo, with SPARQL queries [[4]](#ref-4) | 53 | yes |
| ArDO, an ontology for archival records [[5]](#ref-5) | CQs from the ArDO paper | 12 | no: the research group's own archival ontology |
| DDB-KG [[6]](#ref-6) | the CQs of DDB-KG, the group's earlier knowledge graph of DDB library data | 17 | no: DDB-KG is GEMEA's predecessor |

The sources cover different DDB sectors:
- the Europeana requests cut across all sectors;
- ArCo fits museums and monument preservation;
- ArDO fits archives;
- DDB-KG fits libraries; six of its questions are about audio, which is a media type, not a sector.

No CQ covers the Media Library, Research or Other sectors.

## 2. Pruning

The CQ set was built in three steps.
One person, the GEMEA maintainer, searched the literature and made all inclusion and pruning decisions.
No step asks whether GEMEA's data or queries can answer a question: the steps read the sources and the list of fields DDB publishes for an object.

### 2.1 Step 1: choosing CQ sets

A literature review of ontologies for cultural heritage found 19 CQ sets with 826 CQs in all: 17 released by other projects, plus the group's own two (ArDO, DDB-KG).
AskCQ is counted with its human-written CQs only, without its 68 machine-generated ones.
[Table 3.1](#table-3-1) gives the decision and the reason for each set:

- **ArCo is kept whole.** Of the released sets, it is the one that matches DDB's museum and monument records at the scale of a national catalogue, and it ships SPARQL queries.
- **The group's own two sets are kept whole**, but marked as not independent of GEMEA.
- **PolifoniaCQ is not used.** GEMEA models the metadata of cultural objects, not music content.
- **AskCQ is not used.** Its paper studies methods for writing CQs; it does not describe a cultural heritage ontology.
- **Fourteen narrower sets are not used.** Each is narrower than DDB in sector or scale.

### 2.2 Step 2: turning Europeana requests into CQs

Clough et al. [[1]](#ref-1) released user requests, not CQs.
They labelled each request with subject facets, which say what the request is about, such as "Specific person" or "Specific location".

- **Exclusion:** requests whose only subject facet is "Ambiguous or unclear" are excluded.
- **Grouping:** the remaining requests are grouped by their combination of subject facets; requests that name a medium, such as "pictures", form their own groups.
- **One CQ per frequent combination:** each combination with at least 5 requests becomes one CQ template, so each CQ stands for a kind of question users asked often. A template has placeholders, such as P for a person, L for a place or M for a media type, which a test question fills with concrete values.
- **Added CQs for missing facets:** some facets fall below the cut and would otherwise have no CQ, so each gets one: named events, kinds of events, nationality of the creator, data provider, rights, language and digitisation.

### 2.3 Step 3: screening each CQ

Every CQ in the chosen sets was reworded into GEMEA's terms and screened against the fields DDB publishes for an object.

- **Rewording:** a language model reworded the Europeana requests and the ArCo and ArDO questions; DDB-KG's questions were taken as written. No CQ was written by a language model. Each rewording is stored next to its source text.
- **Rejection:** a CQ is rejected only if it asks for something outside the scope of DDB's object metadata, for one of five reasons:
  1. it is about the catalogue record, not the object;
  2. it asks for object facts that DDB does not publish;
  3. it asks for facts about an event or exhibition (organiser, place, time), not about the object;
  4. it is about versions of a classification scheme;
  5. it is about the content of an authority record.
- **No other cut:** apart from these rejections, sources are taken whole; no CQ is dropped for being hard to answer.

### 2.4 Examples of rewording

Each CQ keeps its source text, the reworded CQ, and a test question with concrete values chosen by the maintainer.

| Source | Source text | Reworded CQ | Test question |
|---|---|---|---|
| Europeana requests [[1]](#ref-1) | "I am looking for pictures of Stuttgart" | Which objects of media type M are related to place L? | Are there pictures of Stuttgart? |
| Europeana requests [[1]](#ref-1) | "Vespasiano Gonzaga di Sabbioneta and Felipe II" | Which objects are about person P? | Which objects are about Ludwig II von Bayern? |
| ArCo [[4]](#ref-4) | "What are the locations that have been used as storage area for a certain cultural property?" | Which places have held object X? | Which museum has in its holdings Dürer's "Self-Portrait in a Fur-Lined Cloak"? |
| ArCo [[4]](#ref-4) | "What is the photographic documentation attached to the catalogue record describing the cultural property X?" | Which images document object X? | Are there images of Asamkirche? |
| ArDO [[5]](#ref-5) | "What are the titles of records labeled with keyword X?" | What are the titles of the records with subject S? | What are the titles of the records of Gounod's Faust opera? |

The rewording maps each source's terms to DDB's: "cultural property" becomes "object", "keyword" becomes "subject", "storage area" becomes "held".
DDB-KG's questions [[6]](#ref-6) were already about DDB data and are taken as written, for example "Look for digitized copies of 'Die Räuber'".

A reworded CQ can still be rejected.
ArCo's "When was the catalogue record about the cultural property X edited or updated?" became "When was the record of object X created or last updated?", and was rejected because it is about the catalogue record, not the object.

## 3. Numbers

### 3.1 Step 1: CQ sets

<a id="table-3-1"></a>

| CQ sets | Sets | CQs | Keep? | Reason |
|---|---:|---:|---|---|
| ArCo [[2]](#ref-2), [[4]](#ref-4) | 1 | 53 | yes | Matches DDB's museum and monument records at the scale of a national catalogue; ships SPARQL queries |
| ArDO [[5]](#ref-5), DDB-KG [[6]](#ref-6) | 2 | 28 ¹ | yes, marked as not independent | The research group's own sets: ArDO for archives, DDB-KG for DDB's library data |
| PolifoniaCQ | 1 | 361 | no | About music content; GEMEA models the metadata of cultural objects |
| AskCQ (human-written CQs only) | 1 | 136 | no | Its paper studies methods for writing CQs; it does not describe a cultural heritage ontology |
| Narrower sets | 14 | 248 | no | Each is narrower than DDB in sector or scale |
| **Total** | **19** | **826** | | |

¹ DDB-KG is counted here with the 16 CQs of its examples page; its paper adds a 17th, which is also taken in, so §1 lists 17.

### 3.2 Step 2: Europeana requests to CQs

| Step | Count |
|---|---:|
| Requests in the released dataset | 240 |
| Excluded: only subject facet "Ambiguous or unclear" | 18 |
| Requests kept | 222 |
| Combinations of subject facets | 84 |
| Combinations with at least 5 requests | 13 |
| Requests in those combinations | 125 |
| CQ templates from this source, including the added CQs for missing facets | 20 |

### 3.3 Step 3: screening, per source

| Source | CQs in | Accepted | Rejected |
|---|---:|---:|---:|
| Europeana requests [[1]](#ref-1) | 20 | 20 | 0 |
| DDB-KG [[6]](#ref-6) | 17 | 17 | 0 |
| ArCo [[2]](#ref-2) | 53 | 24 | 29 |
| ArDO [[5]](#ref-5) | 12 | 5 | 7 |
| **Total** | **102** | **66** | **36** |

### 3.4 Rejected CQs by reason

| Reason | Rejected |
|---|---:|
| About the catalogue record, not the object | 8 |
| Object facts that DDB does not publish | 19 |
| Facts about an event or exhibition | 2 |
| Versions of a classification scheme | 5 |
| Content of the authority record | 2 |
| **Total** | **36** |

## 4. Sample runs

GEMEA holds DDB's EDM data in `https://gemea.ise.fiz-karlsruhe.de/graph/ddbedm` and the same records converted to MOCHO in `https://gemea.ise.fiz-karlsruhe.de/graph/mocho`.
The blocks below run live against the GEMEA SPARQL endpoint when the page loads.
Counts in the text are from GEMEA v2.0 on 17 December 2026; the live blocks may differ after a reload.

<style>table.sparql-results th.rownum, table.sparql-results td.rownum { display: none; }</style>

### 4.1 Objects about Ludwig II of Bavaria

**Question** (from the Europeana requests): Which objects are about person P? Here P is Ludwig II of Bavaria, [GND 118574892](https://d-nb.info/gnd/118574892).
The query counts the records in graph/mocho whose subject is his GND IRI.

```shmarql
PREFIX dcterms: <http://purl.org/dc/terms/>

SELECT (COUNT(DISTINCT ?cho) AS ?records)
WHERE {
  GRAPH <https://gemea.ise.fiz-karlsruhe.de/graph/mocho> {
    ?cho dcterms:subject <https://d-nb.info/gnd/118574892> .
  }
}
```

377 objects in DDB name Ludwig II as their subject through his GND identifier.

### 4.2 Pictures of Stuttgart

**Question** (from the Europeana request "I am looking for pictures of Stuttgart"): Which objects of media type M are related to place L? Here M is Image and L is Stuttgart.
The query counts image records (DDB media type "Image") in graph/mocho whose subject, place or current location is Stuttgart, under its GND, GeoNames or Getty TGN identifier, per property.

```shmarql
PREFIX dcterms: <http://purl.org/dc/terms/>
PREFIX edm: <http://www.europeana.eu/schemas/edm/>
PREFIX mocho: <https://w3id.org/mocho#>

SELECT ?p (COUNT(DISTINCT ?cho) AS ?records)
WHERE {
  GRAPH <https://gemea.ise.fiz-karlsruhe.de/graph/mocho> {
    VALUES ?place { <https://d-nb.info/gnd/4058282-6>
                    <http://sws.geonames.org/2825297> <https://sws.geonames.org/2825297>
                    <http://www.geonames.org/2825297> <https://www.geonames.org/2825297>
                    <http://vocab.getty.edu/tgn/7004425> }
    VALUES ?p { dcterms:subject dcterms:spatial edm:currentLocation }
    ?cho ?p ?place ;
         mocho:mediaType <http://ddb.vocnet.org/medientyp/mt002> .
  }
}
GROUP BY ?p
```

"Pictures of Stuttgart" can be read two ways, and the data answers both:
- **Pictures that show Stuttgart:** 3,920 images via `dcterms:subject` and 3,884 via `dcterms:spatial`; the two sets may overlap.
- **Pictures held in Stuttgart:** 8,628 images have Stuttgart as their current location.

### 4.3 The same question on DDB-EDM

The same question, run on graph/ddbedm, which keeps DDB's own EDM data.
The query also matches the `http` form of the GND IRI and `dc:subject`, which only DDB-EDM uses.

```shmarql
PREFIX dc: <http://purl.org/dc/elements/1.1/>
PREFIX dcterms: <http://purl.org/dc/terms/>
PREFIX edm: <http://www.europeana.eu/schemas/edm/>

SELECT ?p (COUNT(DISTINCT ?cho) AS ?records)
WHERE {
  GRAPH <https://gemea.ise.fiz-karlsruhe.de/graph/ddbedm> {
    VALUES ?place { <https://d-nb.info/gnd/4058282-6> <http://d-nb.info/gnd/4058282-6>
                    <http://sws.geonames.org/2825297> <https://sws.geonames.org/2825297>
                    <http://www.geonames.org/2825297> <https://www.geonames.org/2825297>
                    <http://vocab.getty.edu/tgn/7004425> }
    VALUES ?p { dc:subject dcterms:subject dcterms:spatial edm:currentLocation }
    ?cho ?p ?place ;
         edm:type "IMAGE" .
  }
}
GROUP BY ?p
```

The two graphs give the same counts in different shapes:
- **Media type:** DDB-EDM states it as the literal `edm:type "IMAGE"`; graph/mocho uses an IRI from DDB's media-type vocabulary.
- **Subject:** DDB-EDM states it twice, as `dc:subject` and as `dcterms:subject`; graph/mocho states it once.

### 4.4 Records by Thomas Mann

"Which records have author A as creator or contributor?", with A = Thomas Mann ([GND 118577166](https://d-nb.info/gnd/118577166)), on graph/mocho.
The query counts records that name Mann by his GND IRI and records that name him only as text, and splits each into top-level records and parts of another record.

```shmarql
PREFIX dc: <http://purl.org/dc/elements/1.1/>
PREFIX dcterms: <http://purl.org/dc/terms/>
PREFIX mocho: <https://w3id.org/mocho#>
PREFIX rico: <https://www.ica.org/standards/RiC/ontology#>

SELECT ?via ?isPart (COUNT(DISTINCT ?cho) AS ?records)
WHERE {
  GRAPH <https://gemea.ise.fiz-karlsruhe.de/graph/mocho> {
    { ?cho (mocho:hasCreator|dcterms:contributor) <https://d-nb.info/gnd/118577166> BIND("iri" AS ?via) }
    UNION
    { ?cho (dc:creator|dc:contributor) "Mann, Thomas"@zxx BIND("literal" AS ?via) }
    OPTIONAL { ?cho (<http://rdaregistry.info/Elements/m/object/P30020>|rico:isDirectlyIncludedIn|dcterms:isPartOf) ?parent }
    BIND(BOUND(?parent) AS ?isPart)
  }
}
GROUP BY ?via ?isPart
```

81 records name Mann by his GND IRI (68 top-level records and 13 parts), and 22 name him only by name (11 and 11).
Every record with a linked creator carries `mocho:hasCreator`, so one creator property is enough for the linked case.
The counts are records, not works: an edition and its reprint are two records.

### 4.5 Results on GEMEA v2.0

Seven CQs were run on the GEMEA v2.0 index on 17 December 2026, all on graph/mocho and one also on graph/ddbedm.
Each query ran once cold and once warm with the same result; the table gives the warm time.

| **Question** | **Graph** | **Verdict** | **Answer** | **Seconds** |
|---|---|---|---|---|
| Which objects are about Ludwig II of Bavaria? | mocho | yes | 377 records | 0.13 |
| Are there pictures of Stuttgart? | mocho | yes | 3,920 records | 0.17 |
| Thomas Mann's "Der Zauberberg" | mocho | no | 0 records: Mann occurs only as the subject of such records, never as creator | 0.09 |
| Which paintings were created by Gabriele Münter? | mocho | partial | 3 records by her, none typed as a painting | 0.14 |
| What are the works of Thomas Mann and the DDB objects associated with them? | mocho | partial | 68 top-level records by his GND IRI: records, not works | 0.08 |
| What are Schiller's notable works according to Wikidata? | mocho | yes | 9 works found in DDB titles, led by *Wallenstein* with 422 records (federated query) | 0.75 |
| Which images are linked to Goethe's Faust? | mocho | partial | 8 images: 2 are parts of Faust records, 6 share a parent with them | 22.93 |
| Which images are linked to Goethe's Faust? | ddbedm | partial | the same 8 images | 0.18 |

*Yes* means the query answers the question, *partial* that it answers a narrower form of it, and *no* that the data hold no answer.
On graph/mocho, the creator questions need only `mocho:hasCreator`, plus `dcterms:contributor` for contributors; the Thomas Mann, Schiller and Faust answers are the same with these two properties as with the four agent properties used before.
The verdicts for the other CQs come from runs on the previous release and are not repeated here until they are rerun on v2.0.

## 5. References

<a id="ref-1"></a>[1] Clough, P. D., Hill, T., Paramita, M. L., Goodale, P. (2017). Europeana: What Users Search for and Why. In: *Research and Advanced Technology for Digital Libraries (TPDL 2017)*, LNCS, pp. 207–219. <https://doi.org/10.1007/978-3-319-67008-9_17>

<a id="ref-2"></a>[2] Carriero, V. A., Gangemi, A., Mancinelli, M. L., Marinucci, L., Nuzzolese, A. G., Presutti, V., Veninata, C. (2019). ArCo: The Italian Cultural Heritage Knowledge Graph. In: *The Semantic Web – ISWC 2019*, LNCS, pp. 36–52. <https://doi.org/10.1007/978-3-030-30796-7_3>

<a id="ref-3"></a>[3] Carriero, V. A., Gangemi, A., Mancinelli, M. L., Nuzzolese, A. G., Presutti, V., Veninata, C. (2021). Pattern-based design applied to cultural heritage knowledge graphs: ArCo: The knowledge graph of Italian Cultural Heritage. *Semantic Web* 12(2), 313–357. <https://doi.org/10.3233/SW-200422>

<a id="ref-4"></a>[4] ArCo CQ file, released in the ArCo repository: <https://github.com/ICCD-MiBACT/ArCo/blob/cce42af11f40aaa79a9946b9ea5fe7c8af31355a/ArCo-release/test/1.0/CQ/CQs-SPARQLqueries.txt>

<a id="ref-5"></a>[5] Vsesviatska, O., Tietz, T., Hoppe, F., Sprau, M., Meyer, N., Dessì, D., Sack, H. (2021). ArDO: An Ontology to Describe the Dynamics of Multimedia Archival Records. In: *Proceedings of the 36th Annual ACM Symposium on Applied Computing (SAC '21)*, pp. 1855–1863. ACM. <https://doi.org/10.1145/3412841.3442057>

<a id="ref-6"></a>[6] Tan, M. A., Tietz, T., Bruns, O., Oppenlaender, J., Dessì, D., Sack, H. (2021). DDB-KG: The German Bibliographic Heritage in a Knowledge Graph. In: *6th International Workshop on Computational History (HistoInformatics) at JCDL 2021*, CEUR Workshop Proceedings, vol. 2981. <https://ceur-ws.org/Vol-2981/paper2.pdf>
