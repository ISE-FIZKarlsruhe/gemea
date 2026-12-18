# Purpose:      The linking side of a Werk linking run (werklink-D40): the data quads of each link
#               row, in its path graph and in graph/work (mocho:manifests, or for a playbill the
#               performance triples of the cls-D70 playbill performance link and, from its dc_issued,
#               the performance's time span), and the PROV-CRED triples of the authority file, the linker, its
#               parameters and their values, the run, the run's output and the path graphs.
# Usage:        not run itself; imported by write_werk_rdf.py.
# Inputs:       rows of werk_links.csv (link_gnd_local.py), one at a time; a RunFacts of run_files.py.
# Outputs:      data_quads() yields (triple, graph term) and fills a GraphCounts;
#               linking_triples() returns triples for graph/prov.
# Dependencies: standard library; nquads.py, run_files.py, ner.py.
# Assumptions:  Only --decision baseline is written: a path is a span method (rule-span,
#               model-span). A link row has status "linked". A row without link_kind (runs before
#               2026-12-15) is a manifestation link. Memory holds one set of GND IDs per
#               graph, bounded by the distinct Works of the run (D38 rerun: 9,330), not by its rows,
#               and one set of the playbills' object IDs (Goethe-Faust: 2,987 staged). dc_issued holds
#               DDB's untyped dcterms:issued text.

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

import ner
from nquads import (
    CRM,
    DCTERMS,
    EDM,
    GEMEA,
    GRAPH_WORK,
    LRMOO,
    MLS,
    MO,
    MOCHO,
    OWL,
    PROV,
    PROVCRED,
    RDAC,
    RDFS,
    SKOS,
    VOID,
    XSD,
    Triple,
    decimal,
    integer,
    iri,
    literal,
)
from run_files import RunFacts

GND = "https://d-nb.info/gnd/"
WORK = GEMEA + "work/"
OBJ_ID_RE = re.compile(r"[A-Z0-9]{32}")
GND_URI_RE = re.compile(re.escape(GND) + r"([0-9A-Za-z-]+)")
PATH_OF_SOURCE = {
    "isbd_title": "rule-span",
    "isbd_other_title": "rule-span",
    "volume_rule": "rule-span",
    "flair": "model-span",
}
SPAN_METHOD_OF_PATH = {"rule-span": "rule", "model-span": "flair"}
PATH_COMMENT = {
    "rule-span": "Links whose matched span came from a rule (ISBD title, ISBD other title, volume rule), "
    "made under --decision baseline: exact title, author confirmed, one Work.",
    "model-span": "Links whose matched span came from Flair, made under --decision baseline: exact title, "
    "author confirmed, one Work.",
}
GRAPH_WORK_COMMENT = (
    "All links and Works of the latest run; replaced by each run. Its provenance is that of the run's path graphs."
)
# name in the IRI -> (label, RunFacts field)
PARAMETERS = {
    "decision": ("--decision", "decision"),
    "min-term-length": ("MIN_TERM_LENGTH", "min_term_length"),
    "author-name-token-score": ("--name-threshold", "name_threshold"),
    "search-size": ("--search-size", "search_size"),
    "min-score": ("--min-score; only under --decision score", "min_score"),
}

A = ner.A
NAMED_INDIVIDUAL = ner.NAMED_INDIVIDUAL
ENTITY = ner.ENTITY
DATASET = iri(VOID + "Dataset")
MANIFESTS = iri(MOCHO + "manifests")  # cls-D06: v2 name of isManifestationOf; the writer emits only this direction
MOCHO_OBJECT = GEMEA + "mocho/"  # the transform's record node (constants.py GEMEA_BASE + "mocho/")
# cls-D70: a playbill documents a performance (an IRI per record), and the performance performed the
# Work; the playbill gets no mocho:manifests. Cast is a follow-up.
DOCUMENTS = iri(CRM + "P70_documents")
PERFORMANCE = iri(LRMOO + "F31_Performance")
PERFORMED = iri(LRMOO + "R80_performed")
LINK_KINDS = ("manifestation", "performance")
# cls-D70 fourth and sixth amendments: the playbill's dcterms:issued dates the performance, on a time-span
# IRI (not a blank node, which SPARQL INSERT DATA would split), bounds copied as delivered (cls-D64).
OCCURRED_AT = iri(EDM + "occurredAt")
TIME_SPAN = iri(EDM + "TimeSpan")
BEGIN = iri(EDM + "begin")
END = iri(EDM + "end")
DATE_STATES = ("dated", "undated", "several")
# Work class per type group (cls-D10 decision 2 amendment; step (a), the dc:type lookup, removed by cls-D52 decision 1).
# The keys are the groups of scripts/transform/werk_groups.py other than "not_linked".
GROUP_CLASS = {
    "music": MO + "MusicalWork",
    "libretto": RDAC + "C10001",
    "song": RDAC + "C10001",
    "manuscript": RDAC + "C10001",
    "multivolume": RDAC + "C10001",
    "work": RDAC + "C10001",
}


class RowError(ValueError):
    """A link row the writer cannot turn into triples."""


@dataclass
class GraphCounts:
    """Link rows and triples per path, and the distinct triples of the run (the size of graph/work)."""

    rows: dict[str, int] = field(default_factory=dict)
    triples: dict[str, int] = field(default_factory=dict)
    distinct: int = 0
    kinds: dict[str, int] = field(default_factory=dict)  # link rows per link_kind
    dates: dict[str, int] = field(default_factory=lambda: dict.fromkeys(DATE_STATES, 0))  # performance rows

    @property
    def linked_rows(self) -> int:
        return sum(self.rows.values())


def path_of(source: str) -> str:
    """The path of a link from its matched_span_source."""
    if source not in PATH_OF_SOURCE:
        raise RowError(f"matched_span_source {source!r} is not one of {', '.join(PATH_OF_SOURCE)}")
    return PATH_OF_SOURCE[source]


def run_output(run_id: str) -> str:
    """The run's whole output: an entity, not a named graph."""
    return iri(f"{GRAPH_WORK}/{run_id}")


def path_graph(run_id: str, path: str) -> str:
    return iri(f"{GRAPH_WORK}/{run_id}/{path}")


def link_kind_of(row: dict[str, str]) -> str:
    """The row's link_kind; empty or absent (older runs) is a manifestation."""
    kind = row.get("link_kind") or "manifestation"
    if kind not in LINK_KINDS:
        raise RowError(f"link_kind {kind!r} is not one of {', '.join(LINK_KINDS)}")
    return kind


def link_triples(obj_id: str, gnd_id: str, kind: str = "manifestation") -> list[Triple]:
    """The link sits on the MOCHO object (cls-D10); ddb:item/<id> gets nothing in graph/work.
    A playbill documents a performance of the Work instead (cls-D70)."""
    record = iri(MOCHO_OBJECT + obj_id)
    work = iri(WORK + gnd_id)
    if kind == "performance":
        performance = iri(MOCHO_OBJECT + obj_id + "/performance")
        return [(record, DOCUMENTS, performance), (performance, A, PERFORMANCE), (performance, PERFORMED, work)]
    return [(record, MANIFESTS, work)]


def performance_date(row: dict[str, str]) -> tuple[str, str | None]:
    """The date state of a linked playbill row and its one dc_issued value.

    A missing column (links before a9303af) is undated; an empty cell where the column exists, a cell
    that is not a JSON array of strings, an empty value, or one that is no valid UTF-8 is malformed."""
    cell = row.get("dc_issued")
    if cell is None:
        return "undated", None
    try:
        values = json.loads(cell)
    except ValueError:
        raise RowError(f"dc_issued {cell!r} is not a JSON array") from None
    if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
        raise RowError(f"dc_issued {cell!r} is not a JSON array of strings")
    for value in values:
        if not value.strip():
            raise RowError(f"dc_issued {cell!r} holds an empty value")
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            raise RowError(f"dc_issued {cell!r} holds a value that is no valid UTF-8") from None
    if not values:
        return "undated", None
    if len(values) > 1:
        return "several", None  # which value is the performance date cannot be told
    return "dated", values[0]


def date_triples(obj_id: str, issued: str) -> list[Triple]:
    """The performance's time span, both bounds the delivered value (cls-D70 sixth amendment)."""
    performance = iri(MOCHO_OBJECT + obj_id + "/performance")
    span = iri(MOCHO_OBJECT + obj_id + "/performance/time-span")
    value = literal(issued)
    return [(performance, OCCURRED_AT, span), (span, A, TIME_SPAN), (span, BEGIN, value), (span, END, value)]


def work_triples(gnd_id: str) -> list[Triple]:
    """The class-independent part of a Work: mocho:Work and the GND match, once per Work and graph."""
    work = iri(WORK + gnd_id)
    return [
        (work, A, iri(MOCHO + "Work")),
        (work, iri(SKOS + "exactMatch"), iri(GND + gnd_id)),
    ]


def work_class_triple(gnd_id: str, group: str) -> Triple:
    """The Work's class for one type group; a Work linked from several groups gets each class once."""
    return (iri(WORK + gnd_id), A, iri(GROUP_CLASS[group]))


def data_quads(rows: Iterable[dict[str, str]], run_id: str, counts: GraphCounts) -> Iterator[tuple[Triple, str]]:
    """The quads of every link row, in row order: its path graph first, then graph/work."""
    graph_work = iri(GRAPH_WORK)
    seen: dict[str, set[str]] = {graph_work: set()}
    typed: dict[str, set[Triple]] = {graph_work: set()}  # Work class triples already written per graph
    playbills: set[str] = set()  # object IDs of the performance rows so far; one time span each
    for number, row in enumerate(rows, start=2):  # line 1 of the CSV is the header
        if row["status"] != "linked":
            continue
        try:
            path = path_of(row["matched_span_source"])
            match = GND_URI_RE.fullmatch(row["gnd_uri"])
            if not OBJ_ID_RE.fullmatch(row["obj_id"]) or match is None:
                raise RowError(f"obj_id {row['obj_id']!r} or gnd_uri {row['gnd_uri']!r} is malformed")
            group = row.get("type_group") or ""
            if group not in GROUP_CLASS:
                raise RowError(f"type_group {group!r} is not one of {', '.join(GROUP_CLASS)}")
            kind = link_kind_of(row)
            state, issued = "", None
            if kind == "performance":
                if row["obj_id"] in playbills:
                    raise RowError(f"obj_id {row['obj_id']} has a second performance row")
                playbills.add(row["obj_id"])
                state, issued = performance_date(row)
        except RowError as e:
            raise RowError(f"line {number}: {e}") from None
        gnd_id = match.group(1)
        graph = path_graph(run_id, path)
        counts.rows[path] = counts.rows.get(path, 0) + 1
        counts.kinds[kind] = counts.kinds.get(kind, 0) + 1
        if kind == "performance":
            counts.dates[state] += 1
        for target in (graph, graph_work):
            works = seen.setdefault(target, set())
            classes = typed.setdefault(target, set())
            triples = link_triples(row["obj_id"], gnd_id, kind)
            if issued is not None:
                triples += date_triples(row["obj_id"], issued)
            if gnd_id not in works:
                works.add(gnd_id)
                triples += work_triples(gnd_id)
            class_triple = work_class_triple(gnd_id, group)
            if class_triple not in classes:
                classes.add(class_triple)
                triples.append(class_triple)
            for triple in triples:
                yield triple, target
            if target == graph_work:
                counts.distinct += len(triples)
            else:
                counts.triples[path] = counts.triples.get(path, 0) + len(triples)


def authority_file(facts: RunFacts) -> str | None:
    return ner.urn("authority-file", "gnd", facts.tables_sha256)


def linker(facts: RunFacts) -> str | None:
    return ner.urn("software", "link_gnd_local", facts.step2_commit)


def parameter(name: str) -> str:
    return iri(f"urn:gemea:param:link_gnd_local:{name}")


def parameter_value(value: object) -> str:
    """A setting as a literal: text plain, whole numbers xsd:integer, the rest xsd:decimal."""
    if isinstance(value, str):
        return literal(value)
    if isinstance(value, int):
        return integer(value)
    return decimal(float(str(value)))


def parameter_triples(facts: RunFacts) -> list[ner.MaybeTriple]:
    """The linker's five parameters, and the value each one had in this run."""
    run = ner.urn("linking-run", facts.run_id)
    triples: list[ner.MaybeTriple] = []
    for name, (label, attribute) in PARAMETERS.items():
        triples += [
            (linker(facts), iri(MLS + "hasHyperParameter"), parameter(name)),
            (parameter(name), A, NAMED_INDIVIDUAL),
            (parameter(name), A, iri(MLS + "HyperParameter")),
            (parameter(name), iri(RDFS + "label"), literal(label)),
        ]
        value = getattr(facts, attribute)
        if value is None:
            continue
        setting = iri(f"urn:gemea:param-value:link_gnd_local:{facts.run_id}:{name}")
        triples += [
            (run, iri(MLS + "hasInput"), setting),
            (setting, A, NAMED_INDIVIDUAL),
            (setting, A, iri(MLS + "HyperParameterSetting")),
            (setting, iri(MLS + "specifiedBy"), parameter(name)),
            (setting, iri(MLS + "hasValue"), parameter_value(value)),
        ]
    return triples


def run_triples(facts: RunFacts, counts: GraphCounts) -> list[ner.MaybeTriple]:
    """The linker activity and the run's whole output."""
    run = ner.urn("linking-run", facts.run_id)
    output = run_output(facts.run_id)
    graph_work = iri(GRAPH_WORK)
    triples: list[ner.MaybeTriple] = [
        (run, A, NAMED_INDIVIDUAL),
        (run, A, iri(PROVCRED + "HeuristicEnrichment")),
        (run, A, iri(MLS + "Run")),
        (run, iri(PROVCRED + "refinementOrder"), integer(2)),  # global chain: transform 0, spans 1, linking 2, check 3
        (run, iri(PROV + "startedAtTime"), ner.date_time(facts.linker_start)),
        (run, iri(PROV + "endedAtTime"), ner.date_time(facts.linker_end)),
        (run, iri(PROV + "used"), ner.span_set(facts, "rule")),
        (run, iri(PROV + "used"), ner.span_set(facts, "flair")),
        (run, iri(PROV + "used"), authority_file(facts)),
        (run, iri(PROV + "wasAssociatedWith"), linker(facts)),
        (run, iri(MLS + "executes"), linker(facts)),
        (run, iri(PROVCRED + "affectedPredicate"), MANIFESTS),
        # Only when the run wrote playbill links, so a run without them keeps its bytes ([PROV] Mocho, 2026-12-15).
        (run, iri(PROVCRED + "affectedPredicate"), DOCUMENTS if counts.kinds.get("performance") else None),
        (run, iri(PROVCRED + "affectedPredicate"), PERFORMED if counts.kinds.get("performance") else None),
        (run, iri(PROVCRED + "triplesAdded"), literal(str(counts.distinct), XSD + "nonNegativeInteger")),
        (output, A, NAMED_INDIVIDUAL),
        (output, A, ENTITY),
        (output, A, DATASET),
        (output, iri(PROV + "specializationOf"), graph_work),
        (output, iri(PROV + "wasGeneratedBy"), run),
        (output, iri(VOID + "triples"), integer(counts.distinct)),
        (graph_work, A, NAMED_INDIVIDUAL),
        (graph_work, A, ENTITY),
        (graph_work, A, DATASET),
        (graph_work, iri(RDFS + "comment"), literal(GRAPH_WORK_COMMENT, lang="en")),
    ]
    for path in sorted(counts.rows):
        graph = path_graph(facts.run_id, path)
        triples.append((output, iri(VOID + "subset"), graph))
    return triples


def path_graph_triples(facts: RunFacts, counts: GraphCounts) -> list[ner.MaybeTriple]:
    """Each path graph with its span set, its count and the agents behind its links (the shortcut)."""
    run = ner.urn("linking-run", facts.run_id)
    agents = {
        "rule-span": [linker(facts), ner.rule_script(facts), ner.extractor(facts)],
        "model-span": [linker(facts), ner.model(facts)],
    }
    triples: list[ner.MaybeTriple] = []
    for path in sorted(counts.rows):
        graph = path_graph(facts.run_id, path)
        triples += [
            (graph, A, NAMED_INDIVIDUAL),
            (graph, A, ENTITY),
            (graph, A, DATASET),
            (graph, iri(RDFS + "comment"), literal(PATH_COMMENT[path], lang="en")),
            (graph, iri(PROV + "wasGeneratedBy"), run),
            (graph, iri(PROV + "wasDerivedFrom"), ner.span_set(facts, SPAN_METHOD_OF_PATH[path])),
            (graph, iri(PROV + "wasDerivedFrom"), authority_file(facts)),
            (graph, iri(VOID + "triples"), integer(counts.triples[path])),
        ]
        triples += [(graph, iri(PROV + "wasAttributedTo"), agent) for agent in agents[path]]
    return triples


def linking_triples(facts: RunFacts, counts: GraphCounts) -> list[Triple]:
    """Every triple of the linking side, for graph/prov."""
    authority = authority_file(facts)
    triples: list[ner.MaybeTriple] = [
        (authority, A, NAMED_INDIVIDUAL),
        (authority, A, ENTITY),
        (authority, iri(DCTERMS + "identifier"), ner.checksum(facts.tables_sha256)),
        (authority, iri(DCTERMS + "date"), ner.date(facts.dump_date)),
        (linker(facts), A, NAMED_INDIVIDUAL),
        (linker(facts), A, ner.SOFTWARE_AGENT),
        (linker(facts), A, iri(MLS + "Implementation")),
        (linker(facts), iri(OWL + "versionInfo"), literal(facts.step2_commit)),
    ]
    triples += parameter_triples(facts)
    triples += run_triples(facts, counts)
    triples += path_graph_triples(facts, counts)
    return ner.kept(triples)
