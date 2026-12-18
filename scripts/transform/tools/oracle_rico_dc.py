"""oracle_rico_dc: oracle CSV for sprint-01 draft 32 (RiC-O records write dc:title / dc:identifier, gemea #35).

Usage:   python -m transform.tools.oracle_rico_dc --base-nq BASE.nq --new-nq NEW.nq
             --base-label a0db6f4 --new-label <commit> --out draft32_oracle_<commit>_<date>.csv [--force]
         (run from scripts/)
Inputs:  two transform runs (.nq), one at the branch base and one with draft 32.
Outputs: one CSV, columns measure, scope, <base-label>, <new-label>, expected, match; exit 0 when every row with an
         expectation matches, 1 when one does not or on an error, 2 on a usage error.
Deps:    Python 3.9+, standard library only.
Assumes: N-Quads lines end in "<graph> ."; IRIs hold no blank. The spec's mapping (§D): the base's
         rico:hasOrHadTitle lines removed, its rico:hasOrHadIdentifier lines with the predicate replaced by
         dc:identifier, every other line kept. graph/mocho is compared as a line multiset by an order-free hash
         (the sum of the lines' SHA-256 values mod 2^256), so memory stays flat; graph/ddbedm and graph/prov by
         ordered hashes.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

GRAPH_BASE = "https://gemea.ise.fiz-karlsruhe.de/graph/"
GRAPHS = tuple(f"<{GRAPH_BASE}{name}>" for name in ("ddbedm", "mocho", "prov"))
GRAPH_MOCHO = GRAPHS[1]
RICO = "https://www.ica.org/standards/RiC/ontology#"
TITLE_OLD = f"<{RICO}hasOrHadTitle>"
IDENT_OLD = f"<{RICO}hasOrHadIdentifier>"
DC_TITLE = "<http://purl.org/dc/elements/1.1/title>"
DC_IDENT = "<http://purl.org/dc/elements/1.1/identifier>"
WATCHED = (TITLE_OLD, IDENT_OLD, DC_TITLE, DC_IDENT)
MOD = 1 << 256
HEX_DIGITS = 16


@dataclass
class RunScan:
    """Per-graph lines and hashes; graph/mocho predicate counts and its multiset hash (mapped, for the base)."""

    lines: Counter[str] = field(default_factory=Counter)
    hashes: dict[str, Any] = field(default_factory=dict)
    preds: Counter[str] = field(default_factory=Counter)
    mocho_multiset: int = 0
    mocho_mapped_lines: int = 0
    ident_literal: int = 0      # rico:hasOrHadIdentifier or dc:identifier lines with a literal object
    ident_iri: int = 0

    def sha(self, graph: str) -> str:
        h = self.hashes.get(graph)
        return h.hexdigest()[:HEX_DIGITS] if h is not None else ""

    def multiset(self) -> str:
        return f"{self.mocho_multiset:064x}"[:HEX_DIGITS]


def map_base_line(line: str) -> str | None:
    """The spec's mapping of one graph/mocho base line: None for a removed title line."""
    _s, pred, _rest = line.split(" ", 2)
    if pred == TITLE_OLD:
        return None
    if pred == IDENT_OLD:
        return line.replace(f" {IDENT_OLD} ", f" {DC_IDENT} ", 1)
    return line


def scan_run(path: Path, map_lines: bool) -> RunScan:
    """Stream one .nq file; with map_lines, graph/mocho lines go through map_base_line before hashing."""
    scan = RunScan()
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            body = raw.rstrip("\n")
            if not body.endswith("> ."):
                continue
            graph = body[body.rindex(" <", 0, len(body) - 2) + 1:-2]
            scan.lines[graph] += 1
            scan.hashes.setdefault(graph, hashlib.sha256()).update(raw.encode("utf-8"))
            if graph != GRAPH_MOCHO:
                continue
            pred = body.split(" ", 2)[1]
            scan.preds[pred] += 1
            if pred in (IDENT_OLD, DC_IDENT):
                obj = body.split(" ", 2)[2]
                if obj.startswith("<"):
                    scan.ident_iri += 1
                else:
                    scan.ident_literal += 1
            mapped = map_base_line(body) if map_lines else body
            if mapped is None:
                continue
            scan.mocho_mapped_lines += 1
            digest = hashlib.sha256(mapped.encode("utf-8")).digest()
            scan.mocho_multiset = (scan.mocho_multiset + int.from_bytes(digest, "big")) % MOD
    return scan


def build_rows(base: RunScan, new: RunScan) -> list[list[Any]]:
    """The oracle rows: measure, scope, base, new, expected, match."""
    rows: list[list[Any]] = []

    def row(measure: str, scope: str, b: Any, n: Any, exp: Any = "") -> None:
        match = "" if exp == "" else ("yes" if str(n) == str(exp) else "no")
        rows.append([measure, scope, b, n, exp, match])

    for graph in GRAPHS:
        if graph == GRAPH_MOCHO:
            row("lines", graph, base.lines[graph], new.lines[graph], base.lines[graph] - base.preds[TITLE_OLD])
            row("sha256_ordered", graph, base.sha(graph), new.sha(graph))
        else:
            row("lines", graph, base.lines[graph], new.lines[graph], base.lines[graph])
            row("sha256_ordered", graph, base.sha(graph), new.sha(graph), base.sha(graph))
    row("mocho_multiset_after_mapping", "graph/mocho", base.multiset(), new.multiset(), base.multiset())
    row("mocho_lines_after_mapping", "graph/mocho", base.mocho_mapped_lines, new.mocho_mapped_lines,
        base.mocho_mapped_lines)
    row("pred_lines", TITLE_OLD, base.preds[TITLE_OLD], new.preds[TITLE_OLD], 0)
    row("pred_lines", IDENT_OLD, base.preds[IDENT_OLD], new.preds[IDENT_OLD], 0)
    row("pred_lines", DC_TITLE, base.preds[DC_TITLE], new.preds[DC_TITLE], base.preds[DC_TITLE])
    row("pred_lines", DC_IDENT, base.preds[DC_IDENT], new.preds[DC_IDENT],
        base.preds[DC_IDENT] + base.preds[IDENT_OLD])
    row("identifier_objects", "literal", base.ident_literal, new.ident_literal, base.ident_literal)
    row("identifier_objects", "iri", base.ident_iri, new.ident_iri, base.ident_iri)
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("--base-nq", "--new-nq", "--out"):
        parser.add_argument(name, type=Path, required=True)
    parser.add_argument("--base-label", required=True)
    parser.add_argument("--new-label", required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    for path in (args.base_nq, args.new_nq):
        if not path.is_file():
            print(f"ERROR: {path} not found", file=sys.stderr)
            return 1
    if args.out.exists() and not args.force:
        print(f"ERROR: {args.out} exists; pass --force to overwrite", file=sys.stderr)
        return 1
    if not args.out.parent.is_dir():
        print(f"ERROR: output folder {args.out.parent} does not exist", file=sys.stderr)
        return 1

    rows = build_rows(scan_run(args.base_nq, map_lines=True), scan_run(args.new_nq, map_lines=False))
    tmp = args.out.with_suffix(args.out.suffix + ".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["measure", "scope", args.base_label, args.new_label, "expected", "match"])
        writer.writerows(rows)
    tmp.replace(args.out)
    mismatches = [r for r in rows if r[5] == "no"]
    for r in mismatches:
        print(f"MISMATCH {r[0]} {r[1]}: {r[3]} (expected {r[4]})", file=sys.stderr)
    print(f"wrote {len(rows)} rows to {args.out}; {len(mismatches)} mismatches")
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())
