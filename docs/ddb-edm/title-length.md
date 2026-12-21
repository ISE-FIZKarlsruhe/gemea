---
title: "Title Length in DDB Library Records"
nav_order: 20
---
# Title Length in DDB Library Records

The titles of the DDB's library records are long in the early modern period and short from the Enlightenment on.
This page relates these changes to publishing conventions, to cataloguing, and to the kinds of record that were digitised in each period.
[§1](#1-title-length-per-25-year-period) shows title length per 25-year period, [§2](#2-corpus) describes the corpus and the word-length thresholds, [§3](#3-visual-encoding) explains how the figure encodes them, [§4](#4-title-length-by-period) goes through the periods from 1500 to 2024, and [§5](#5-caveats) names the limits of the data.

1. **Early modern titles are long**: in each period from 1525 to 1749, more than 60 % of the titles have 13 words or more ([§4.1](#41-early-modern-long-titles-15001724)).
2. **The decline after 1725 comes mostly from periodical issues**, whose titles are shorter than those of books; among **monographs**, long titles decline gradually, and the **decline of Latin** explains little of the change ([§4.2](#42-the-enlightenment-decline-17251799), [§4.3](#43-the-nineteenth-century-low-point-18001874)).
3. **Medium titles peak in 1975–1999**, a period with many **articles**; free-standing **ISBD separators**, which count as words, are rarer then than before ([§4.5](#45-medium-titles-19751999)).
4. **Longer titles return after 2000**, when **periodical issues** almost disappear from the records ([§4.6](#46-longer-titles-after-2000)).

## 1. Title length per 25-year period

Figure 1 groups the dated titles (§2.1) by 25-year period, from 1500 to 2049, and draws each period as a book.
The height of a book is the number of records in the period, and its three bands give the shares of short, medium and long titles, shaded by their deviation from the average (§3).
In 1575–1599, for example, 70.3 % of the titles are long, the largest share of any period, so the long band of that book is the darkest in the figure.

<iframe src="/images/fig_title_lengths.html?v=2" title="DDB title lengths per 25-year period, 1500–2049" style="width:100%;height:640px;border:0;" loading="lazy"></iframe>

**Figure 1.** Title length of the dated DDB library titles per 25-year period, 1500–2049. Height: number of records; bands: short, medium and long titles, shaded by their deviation from the average. Hover over a book to see its numbers.

## 2. Corpus

### 2.1 Source and selection

The corpus is drawn from the DDB Library sector, 18,570,245 objects in the 2026 snapshot.
Two filters follow: records that are not parts of a text, selected by hierarchy type, and `dc:language` ∈ {ger, gmh, nds, lat}.
This yields **9,213,339 records** (49.6 % of the sector): German 8,716,820 (94.6 %), Latin 493,712 (5.4 %), Low German 1,523 and Middle High German 1,284.
No further filter is applied on `dc:type`, provider or period.

Of these, 8,618,259 titles are dated from the date fields and 73,989 from a year in the title; 521,091 (5.7 %) are undated.
Figure 1 shows the **8,674,676** dated titles from 1500 to 2049; the 17,572 titles dated 1400–1499 fall outside its periods, and years before 1400 are not accepted.

Length is the whitespace word count of the lowercased title, so free-standing ISBD separators (` : `, ` / `, the dash in `. - `) count as words.
*Geschichte der deutschen Literatur : ein Überblick*, for example, counts 7 words.
A second count, without German stopwords (NLTK list) and strings without a letter, gives medians 2–7 words lower.

### 2.2 Word-length thresholds

The thresholds sit near the quartiles of the word count (p25 ≈ 3, p75 ≈ 13), so the two outer groups are of similar size (Table 1).
In every period from 1500 to 1724, 53–70 % of the titles fall in the long group.

**Table 1.** Word-length categories of all titles in the corpus, dated or not.

| Category | Threshold | Basis | Records | Share |
|---|---|---|---:|---:|
| Short | ≤ 3 words | ≈ p25 | 2,503,412 | 27.2 % |
| Medium | 4–12 words | p25–p75 | 4,188,253 | 45.5 % |
| Long | ≥ 13 words | ≈ p75 | 2,521,674 | 27.4 % |

## 3. Visual encoding

### 3.1 Height

Book height scales linearly with the number of records, normalised to the largest period, 1900–1924 (§4.4).
The minimum height is 28 px, so that periods with few records stay visible; periods with 100 records or fewer are dropped.

### 3.2 Bands and shading

The three bands are stacked from bottom to top as short, medium and long, and their heights give the period's shares.
Their shade gives the deviation of each share from the average of the plotted titles (short 27.9 %, medium 44.9 %, long 27.2 %): the base colour turns darker above the average and lighter below it, scaled to the largest deviation across all periods.
The shading is therefore relative: a period with 30 % long titles has a darker long band, although 30 % is low for the early modern period.

### 3.3 Event markers and Latin shares

Dashed vertical lines mark events from Luther's theses (1517) to the Second World War (1939), among them the first Frankfurt *Messkatalog* (1564).
The marker at 1765, Nicolai's *Allgemeine deutsche Bibliothek*, stands for the commercial shift of the Aufklärung rather than for its start, which lies roughly in the 1680s–1720s.
Three Latin shares from Wittmann [[1]](#ref-1) (p. 122) are annotated at 1740, 1770 and 1800 (§4.2).

## 4. Title length by period

### 4.1 Early modern long titles (1500–1724)

Before 1700, 62.8 % of the titles are long, with a median of 19 words.
The long share rises from 53.3 % in 1500–1524 to 70.3 % in 1575–1599 (median 23 words) and remains between 63.5 % and 66.3 % until 1724.
This is consistent with early modern German title-page practice, in which the title page served as a table of contents and combined subtitle, place of publication, printer and dedicatee in one string.
Latin scholarly titles (*dissertationes*, *tractatus de*, *commentarii in*) are long for the same reason.
The first Frankfurt *Messkatalog* (1564) lists new titles without shortening them.

The Thirty Years' War (1618–1648) appears in the number of records rather than in title length: 1625–1649 contains 46,624 records, against 70,934 in 1600–1624 and 74,698 in 1650–1674, while the long share stays at 63.5–65.9 %.
The dip is consistent with disrupted trade and paper supply, but it also reflects what survived and was later digitised (§5).

### 4.2 The Enlightenment decline (1725–1799)

Long titles decline in two steps.
From 1725–1749 to 1750–1774, the long share falls from 60.4 % to 42.8 % and the median from 19 to 10 words.
Into 1775–1799, the long share falls to 33.2 % and the median to 8 words, while the number of records grows 1.7 times (283,642 against 167,584).
The titles that leave the long band move into the medium band (34.6 % → 43.3 %); the short band changes little (22.6 % → 23.5 %).

Much of the decline comes from the composition of the corpus.
Periodical issues (hierarchy type *Issue*) make up 18.9 % of the records in 1725–1749, 38.0 % in 1750–1774 and 40.6 % in 1775–1799, and their titles are shorter than those of monographs (median 4–7 words against 16–27).
Among monographs (hierarchy type *Monograph*), the long share falls only from 77.3 % to 70.8 % and 61.0 %.
These shares come from a separate check that dates each record by its earliest publication date only, without the fallback to a year in the title; its counts therefore lie 1–4 % below those of Figure 1, and §4.3–§4.6 use the same check.

Three further explanations are possible:

1. **Latin displacement.** Wittmann [[1]](#ref-1) (p. 122) documents the decline of Latin among the Leipzig *Meßnovitäten*: 27.7 % in 1740, 14.3 % in 1770 and 4.0 % in 1800. In the DDB records, however, Latin titles are not longer than German ones in 1725–1749 (60.2 % against 59.0 % long), and the decline occurs mainly among the German titles (59.0 % → 38.3 % long). With the Latin share held at its 1725–1749 level (35.6 %), the long share of 1750–1774 in the check would be about 44.6 % instead of 41.8 %, so the change in language accounts for about 3 of the 18 points.
2. **Vernacular publishing norms.** The Aufklärung and the Sturm und Drang may have favoured short vernacular titles, such as Goethe's *Die Leiden des jungen Werthers* (1774; 5 words in the DDB record). This is not tested here.
3. **Commercial expansion.** The rise of the Leipzig Book Fair over Frankfurt and the growth of commission trade widened the reading public beyond scholars and clergy, and almanacs, *Lesebücher* and moral weeklies carry shorter titles than dissertations and sermons. The rising share of periodical issues is consistent with this explanation.

Whether the decline among monographs reflects a change in publishing or in how the libraries later described the books is not tested here.

### 4.3 The nineteenth-century low point (1800–1874)

The decline continues after 1800: 1800–1824 has 21.9 % long titles and a median of 6 words, and 1825–1849 has the fewest long titles (16.8 %) and the most short ones (36.9 %) of any period.
In 1850–1874, the long share rises slightly to 19.4 %, with the median at 6 words.

Periodical issues make up 62.5 %, 71.4 % and 79.8 % of the records in these three periods, and monographs 5.6–10.2 %.
Among monographs, the long share stays near half (51.9 %, 50.6 % and 47.3 %), so the low point most likely reflects which records were digitised rather than shorter book titles.
The *Börsenverein* (founded 1825) may have contributed, if its trade conventions separated title, subtitle and imprint into distinct fields; this is not tested here.

### 4.4 Modern commercial publishing (1875–1949)

The periods 1875–1899 and 1900–1924 contain the most records (1,451,602 and 1,891,190), followed by 1850–1874 (1,190,737) and 1925–1949 (1,127,662).
From 1875 to 1949, the long shares are 25.4 %, 24.0 % and 26.5 %, with a median of 7 words, and thus higher than in 1825–1849.
Periodical issues make up 67.0 %, 77.6 % and 84.3 % of the records and monographs 1.8–7.2 %; among monographs, the long share continues to fall (39.2 %, 37.8 % and 35.8 %).
Whether series such as Reclam's Universal-Bibliothek (from 1867) shaped the median is not tested here.

The smaller number of records in 1925–1949 is consistent with the hyperinflation of 1923 and with the *Reichsschrifttumskammer* (1933), which controlled and censored the trade.
The periods after 1950 are smaller still, because of copyright (§5).

### 4.5 Medium titles (1975–1999)

The 1975–1999 period has the highest share of medium titles (63.6 % against 45.5 % overall), and its short share falls to 18.7 %.
In this period, periodical issues make up 13.3 % of the records and articles (hierarchy type *Article*) 44.9 %, so the medium band may reflect the titles of articles rather than of books.

ISBD, widely adopted from the 1970s, writes the title field as *main title ` : ` subtitle*, and the colon counts as a word (§2.1).
The data do not support this as the main cause: a free-standing ` : ` occurs in 14.9 % of the titles in 1975–1999 (17.4 % of the monographs), against 44.2–47.4 % in 1875–1949.
A higher share of academic titles with subtitles after the war is a further possible cause; it is not tested here.

### 4.6 Longer titles after 2000

The 2000–2024 period has 8.2 % short, 59.4 % medium and 32.4 % long titles and a median of 10 words, the highest since 1750–1774.
Periodical issues make up 0.4 % of its records and monographs 80.2 %.
Among monographs, the long share (35.8 %) equals that of 1925–1949, so the longer titles most likely reflect the absence of the shorter issue titles.
The records of this period come mainly from one provider, the Deutsche Nationalbibliothek (84.0 %), so its cataloguing practice, such as adding subtitle and series information to the title field, may also play a part; this is not tested here.

## 5. Caveats

- **Digitised records, not book production.** The heights reflect what libraries chose to digitise and what survived, not how many books were printed. The periods after 1950 are small (105,051 and 107,852 records) because works in copyright are rarely digitised; the rise in 2000–2024 (623,625) comes mainly from one provider (§4.6).
- **Undated titles.** The undated titles (§2.1) are excluded from Figure 1. They have more medium and long titles than the dated ones (54.7 % and 30.7 %, median 9 words), so periods with poorer date metadata may be under-represented.
- **Recent periods.** The 2000–2024 period covers about 25 years of digital acquisition, and its composition will change as the DDB adds records. The 2025–2049 period (2,506 records) is partial and probably includes misdated records.

## 6. References

<a id="ref-1"></a>[1] Reinhard Wittmann. 1999. *Geschichte des deutschen Buchhandels*. 2nd edn. C.H. Beck, München. ISBN 3-406-42104-0
