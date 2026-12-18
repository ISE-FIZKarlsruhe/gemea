#!/usr/bin/env python3
"""count_mocho_node_iris: count the node IRIs of graph/mocho that are internal DDB IDs (draft 18 oracle).

Usage:   python3 scripts/transform/tools/count_mocho_node_iris.py <items.nq> --out <file.csv> [--force]
Inputs:  one transform N-Quads file (graph/mocho and graph/ddbedm lines), streamed line by line.
Outputs: CSV with columns measure, predicate, triples; exit 0 ok, 1 failure, 2 usage error.
Deps:    stdlib only.
Assumes: one quad per line, the graph IRI is the last term before " ."; subject and predicate hold no
         blank. Measures:
           urn_subject / urn_object          a urn:ddbedm: IRI in graph/mocho, per predicate
           relative_object                   an object IRI with no scheme (bare internal ID) in graph/mocho
           minted_subject / minted_object    a GeMeA node IRI <GEMEA_BASE><class>/<id> in graph/mocho, the
                                             predicate column holding the class segment
           partof_item                       a graph/mocho isPartOf/RiC-O object that is a DDB item URL
           partof_item_physicalthing         of these, URLs whose ID is the about of an edm:PhysicalThing in
                                             graph/ddbedm (an ID DDB has no item for)
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

MOCHO_GRAPH = "<https://gemea.ise.fiz-karlsruhe.de/graph/mocho>"
DDBEDM_GRAPH = "<https://gemea.ise.fiz-karlsruhe.de/graph/ddbedm>"
GEMEA_BASE = "https://gemea.ise.fiz-karlsruhe.de/mocho/"
MINTED_CLASSES = ("agent", "place", "concept", "physicalthing")
DDB_ITEM = "http://www.deutsche-digitale-bibliothek.de/item/"
RDF_TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
EDM_PHYSICAL_THING = "<http://www.europeana.eu/schemas/edm/PhysicalThing>"
PARTOF_PREDICATES = (
    "<http://purl.org/dc/terms/isPartOf>",
    "<https://www.ica.org/standards/RiC/ontology#isDirectlyIncludedIn>",
)


def die(message: str) -> None:
    """Print an error and exit 1."""
    print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(1)


def split_quad(line: str) -> tuple[str, str, str, str] | None:
    """(subject, predicate, object, graph) of one N-Quads line, or None for a blank or comment line."""
    line = line.rstrip("\n")
    if not line.strip() or line.startswith("#") or not line.endswith(" ."):
        return None
    subject, predicate, rest = line.split(" ", 2)
    obj, graph = rest[:-2].rsplit(" ", 1)
    return subject, predicate, obj, graph


def minted_class(term: str) -> str:
    """The class segment of a GeMeA node IRI (<GEMEA_BASE><class>/<id>), else ""."""
    if not term.startswith("<" + GEMEA_BASE):
        return ""
    segment = term[len(GEMEA_BASE) + 1:].split("/", 1)
    return segment[0] if len(segment) == 2 and segment[0] in MINTED_CLASSES else ""


def is_relative(term: str) -> bool:
    """True for an IRI term without a scheme, e.g. <YMNQO73H64XGDEZZUNM4S6QIXXUVSUCZ>."""
    return term.startswith("<") and ":" not in term


def count_quads(lines: Iterable[str]) -> Counter[tuple[str, str]]:
    """Count the measures of the module docstring over an iterable of N-Quads lines."""
    counts: Counter[tuple[str, str]] = Counter()
    physical_things: set[str] = set()
    partof_items: Counter[tuple[str, str]] = Counter()   # (predicate, item ID) -> triples
    for line in lines:
        quad = split_quad(line)
        if quad is None:
            continue
        subject, predicate, obj, graph = quad
        if graph == DDBEDM_GRAPH:
            if predicate == RDF_TYPE and obj == EDM_PHYSICAL_THING and subject.startswith("<urn:ddbedm:"):
                physical_things.add(subject[len("<urn:ddbedm:"):-1])
            continue
        if graph != MOCHO_GRAPH:
            continue
        if subject.startswith("<urn:ddbedm:"):
            counts[("urn_subject", predicate)] += 1
        if obj.startswith("<urn:ddbedm:"):
            counts[("urn_object", predicate)] += 1
        if is_relative(obj):
            counts[("relative_object", predicate)] += 1
        if minted_class(subject):
            counts[("minted_subject", minted_class(subject))] += 1
        if minted_class(obj):
            counts[("minted_object", minted_class(obj))] += 1
        if predicate in PARTOF_PREDICATES and obj.startswith("<" + DDB_ITEM):
            partof_items[(predicate, obj[len(DDB_ITEM) + 1:-1])] += 1
    for (predicate, item_id), n in partof_items.items():
        counts[("partof_item", predicate)] += n
        if item_id in physical_things:
            counts[("partof_item_physicalthing", predicate)] += n
    return counts


def write_csv(counts: Counter[tuple[str, str]], out: Path) -> None:
    """Write the counts sorted by measure and predicate, through a .tmp file."""
    tmp = out.with_suffix(out.suffix + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["measure", "predicate", "triples"])
        for (measure, predicate), n in sorted(counts.items()):
            writer.writerow([measure, predicate.strip("<>"), n])
    tmp.replace(out)


def main() -> int:
    """Parse arguments, run the pre-flight checks, count and write."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("nq", type=Path, help="transform N-Quads file")
    parser.add_argument("--out", type=Path, required=True, help="CSV to write")
    parser.add_argument("--force", action="store_true", help="overwrite an existing --out")
    args = parser.parse_args()

    if not args.nq.is_file():
        die(f"{args.nq} not found (path of the transform's items-*.nq?)")
    if args.out.exists() and not args.force:
        die(f"{args.out} exists (use --force to overwrite)")
    if not args.out.parent.is_dir():
        die(f"{args.out.parent} does not exist (create the output folder first)")

    with args.nq.open(encoding="utf-8") as fh:
        counts = count_quads(fh)
    write_csv(counts, args.out)
    print(f"wrote {len(counts)} rows to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
