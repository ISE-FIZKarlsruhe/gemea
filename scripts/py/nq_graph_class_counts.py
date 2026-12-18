#!/usr/bin/env python3
"""
Purpose:  Count an N-Quads file per named graph (lines) and the rdf:type classes per graph
          (lines and distinct subject-class pairs). Used to record transform runs and to diff
          a later run against a baseline.
Usage:    .venv/bin/python scripts/py/nq_graph_class_counts.py <file.nq> [--out CSV]
Inputs:   N-Quads written by the transform (one quad per line, graph IRI last before " .").
Outputs:  CSV (default data/processed/analysis/nq_graph_class_counts_<YYYYMMDD>.csv) with columns
          kind,graph,key,lines,distinct_subjects; kind = graph | class.
Deps:     standard library only.
Assumes:  Every line ends with "<graph> ." (the transform writes no default-graph triples).
          Memory is bounded by the set of distinct typed (graph, subject, class) triples.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RDF_TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"


def short_graph(graph: str) -> str:
    """Last path segment of a graph IRI written as <...>."""
    return graph.strip("<>").rstrip("/").rsplit("/", 1)[-1]


def count(path: Path) -> tuple[Counter[str], Counter[tuple[str, str]], Counter[tuple[str, str]], int]:
    """Return lines per graph, type lines per (graph, class), distinct subjects per (graph, class), bad lines."""
    graphs: Counter[str] = Counter()
    type_lines: Counter[tuple[str, str]] = Counter()
    typed: set[tuple[str, str, str]] = set()
    bad = 0
    with path.open(encoding="utf-8") as handle:
        for raw in handle:
            line = raw.rstrip()
            if not line or line.startswith("#"):
                continue
            body, _, tail = line.rpartition(" ")
            head, _, graph = body.rpartition(" ")
            if tail != "." or not graph.startswith("<"):
                bad += 1
                continue
            name = short_graph(graph)
            graphs[name] += 1
            parts = head.split(" ", 2)
            if len(parts) == 3 and parts[1] == RDF_TYPE:
                cls = parts[2].strip("<>")
                type_lines[(name, cls)] += 1
                typed.add((name, parts[0], cls))
    subjects: Counter[tuple[str, str]] = Counter((g, c) for g, _, c in typed)
    return graphs, type_lines, subjects, bad


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("nq", type=Path)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    if not args.nq.is_file():
        sys.exit(f"ERROR: input not found: {args.nq}")
    out = args.out or REPO / "data/processed/analysis" / f"nq_graph_class_counts_{dt.date.today():%Y%m%d}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)

    graphs, type_lines, subjects, bad = count(args.nq)
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["kind", "graph", "key", "lines", "distinct_subjects"])
        for graph, n in sorted(graphs.items()):
            writer.writerow(["graph", graph, "", n, ""])
        for (graph, cls), n in sorted(type_lines.items(), key=lambda kv: (kv[0][0], -kv[1], kv[0][1])):
            writer.writerow(["class", graph, cls, n, subjects[(graph, cls)]])
    if bad:
        print(f"WARNING: {bad} lines not parsed as quads", file=sys.stderr)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
