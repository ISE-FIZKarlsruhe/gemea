#!/usr/bin/env python3
"""
Purpose:  Count the lines of chosen predicates in an N-Quads file per named graph and object kind
          (iri, blank, literal). Used to measure transform output before and after a fix, e.g.
          dc:contributor / dc:publisher with IRI objects (gemea sprint-01 draft 48).
Usage:    .venv/bin/python scripts/py/nq_predicate_object_kinds.py <file.nq> --predicate IRI [--predicate IRI ...]
                 [--out CSV] [--force]
Inputs:   N-Quads written by the transform (one quad per line, graph IRI last before " .").
          --predicate takes full IRIs without angle brackets; repeat it for several.
Outputs:  CSV (default data/processed/analysis/nq_predicate_object_kinds_<YYYYMMDD>.csv) with columns
          graph,predicate,object_kind,lines. Exit 0 = written, 1 = failure, 2 = usage error.
Deps:     standard library only.
Assumes:  Every line ends with "<graph> ." (the transform writes no default-graph triples).
          Reads line by line; memory holds only the counters. An existing --out is not overwritten
          unless --force is given.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FIELDS = ["graph", "predicate", "object_kind", "lines"]


def short_graph(graph: str) -> str:
    """Last path segment of a graph IRI written as <...>."""
    return graph.strip("<>").rstrip("/").rsplit("/", 1)[-1]


def object_kind(term: str) -> str:
    """iri, blank or literal for an N-Triples object term."""
    if term.startswith("<"):
        return "iri"
    if term.startswith("_:"):
        return "blank"
    return "literal"


def count(path: Path, predicates: set[str]) -> tuple[Counter[tuple[str, str, str]], int]:
    """Return lines per (graph, predicate, object kind) for the chosen predicates, and unparsed lines."""
    wanted = {f"<{p}>" for p in predicates}
    counts: Counter[tuple[str, str, str]] = Counter()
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
            parts = head.split(" ", 2)
            if len(parts) != 3:
                bad += 1
                continue
            if parts[1] in wanted:
                counts[(short_graph(graph), parts[1].strip("<>"), object_kind(parts[2]))] += 1
    return counts, bad


def preflight(args: argparse.Namespace, out: Path) -> None:
    """Stop before reading the input if the paths or arguments are wrong."""
    if not args.nq.is_file():
        sys.exit(f"ERROR: input not found: {args.nq} (check the path to the .nq file)")
    for predicate in args.predicate:
        if predicate.startswith("<") or "://" not in predicate:
            sys.exit(f"ERROR: --predicate {predicate!r} is not a full IRI without angle brackets")
    if out.exists() and not args.force:
        sys.exit(f"ERROR: {out} exists (pass --force to overwrite, or choose another --out)")
    out.parent.mkdir(parents=True, exist_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("nq", type=Path)
    parser.add_argument("--predicate", action="append", required=True)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    out = args.out or REPO / "data/processed/analysis" / f"nq_predicate_object_kinds_{dt.date.today():%Y%m%d}.csv"
    preflight(args, out)

    counts, bad = count(args.nq, set(args.predicate))
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(FIELDS)
        for (graph, predicate, kind), n in sorted(counts.items()):
            writer.writerow([graph, predicate, kind, n])
    if bad:
        print(f"WARNING: {bad} lines not parsed as quads", file=sys.stderr)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
