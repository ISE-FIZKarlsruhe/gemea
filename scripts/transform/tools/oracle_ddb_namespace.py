"""oracle_ddb_namespace: oracle CSV for sprint-01 drafts 01 and 03 (DDB structural fields in the DDB-EDM namespace,
gemea #5, #7).

Usage:   python -m transform.tools.oracle_ddb_namespace --base-nq BASE.nq --new-nq NEW.nq
             --base-stats BASE-stats.json --new-stats NEW-stats.json --sql-csv ddb_structural_fields_<date>.csv
             --base-label de989a0 --new-label <commit> --out draft01_oracle_<commit>_<date>.csv [--force]
         (run from scripts/)
Inputs:  two transform runs (.nq and -stats.json), one at the branch base and one with the fix; the [SQL] CSV of
         ddb_structural_fields.sql over the same subset (its All / All rows give the expected line counts).
Outputs: one CSV, columns measure, scope, <base-label>, <new-label>, expected, match; exit 0 when every row with an
         expectation matches, 1 when one does not or on an error, 2 on a usage error.
Deps:    Python 3.9+, standard library only.
Assumes: N-Quads lines end in "<graph> ."; IRIs hold no blank. The spec's mapping (§D), applied to the base: the two
         old predicates become their DDBEDM_NS forms, every other line is kept. graph/ddbedm is compared as a line
         multiset by an order-free hash (sum of the lines' SHA-256 values mod 2^256); graph/mocho and graph/prov by
         ordered hashes.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

GRAPH_BASE = "https://gemea.ise.fiz-karlsruhe.de/graph/"
GRAPHS = tuple(f"<{GRAPH_BASE}{name}>" for name in ("ddbedm", "mocho", "prov"))
GRAPH_DDBEDM = GRAPHS[0]
DDB = "http://www.deutsche-digitale-bibliothek.de/"
KEYS = ("aggregationEntity", "hierarchyPosition")
OLD = {key: f"<{DDB}{key}>" for key in KEYS}
NEW = {key: f"<{DDB}edm/{key}>" for key in KEYS}
STATS_KEYS = {key: (f"ddb:{key}", f"ddb:edm/{key}") for key in KEYS}
STATS_PATH = ("ddbedm_vocab", "properties_all")
MOD = 1 << 256
HEX_DIGITS = 16


@dataclass
class RunScan:
    """Per-graph lines and hashes; old and new predicate lines; graph/ddbedm multiset hash."""

    lines: Counter[str] = field(default_factory=Counter)
    hashes: dict[str, Any] = field(default_factory=dict)
    preds: Counter[str] = field(default_factory=Counter)
    old_anywhere: int = 0      # lines in any graph with an old predicate or object
    multiset: int = 0

    def sha(self, graph: str) -> str:
        h = self.hashes.get(graph)
        return h.hexdigest()[:HEX_DIGITS] if h is not None else ""


def scan_run(path: Path, map_lines: bool) -> RunScan:
    """Stream one .nq file; with map_lines, graph/ddbedm lines get the new predicates before hashing."""
    scan = RunScan()
    old_terms = tuple(OLD.values())
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            body = raw.rstrip("\n")
            if not body.endswith("> ."):
                continue
            graph = body[body.rindex(" <", 0, len(body) - 2) + 1:-2]
            scan.lines[graph] += 1
            scan.hashes.setdefault(graph, hashlib.sha256()).update(raw.encode("utf-8"))
            if any(term in body for term in old_terms):
                scan.old_anywhere += 1
            if graph != GRAPH_DDBEDM:
                continue
            subject, pred, rest = body.split(" ", 2)
            scan.preds[pred] += 1
            if map_lines:
                for key in KEYS:
                    if pred == OLD[key]:
                        body = f"{subject} {NEW[key]} {rest}"
            digest = hashlib.sha256(body.encode("utf-8")).digest()
            scan.multiset = (scan.multiset + int.from_bytes(digest, "big")) % MOD
    return scan


def sql_expected(path: Path) -> dict[str, int]:
    """n_values of the All / All row per property."""
    with open(path, newline="", encoding="utf-8") as fh:
        return {r["property"]: int(r["n_values"]) for r in csv.DictReader(fh)
                if r["sector_label"] == "All" and r["class"] == "All"}


def _vocab(stats: dict[str, Any]) -> dict[str, Any]:
    node: Any = stats
    for key in STATS_PATH:
        node = node.get(key) if isinstance(node, dict) else None
    return node if isinstance(node, dict) else {}


def build_rows(base: RunScan, new: RunScan, base_stats: dict[str, Any], new_stats: dict[str, Any],
               expected: dict[str, int]) -> list[list[Any]]:
    """The oracle rows: measure, scope, base, new, expected, match."""
    rows: list[list[Any]] = []

    def row(measure: str, scope: str, b: Any, n: Any, exp: Any = "") -> None:
        match = "" if exp == "" else ("yes" if str(n) == str(exp) else "no")
        rows.append([measure, scope, b, n, exp, match])

    for graph in GRAPHS:
        row("lines", graph, base.lines[graph], new.lines[graph], base.lines[graph])
        row("sha256_ordered", graph, base.sha(graph), new.sha(graph), "" if graph == GRAPH_DDBEDM else base.sha(graph))
    row("ddbedm_multiset_after_mapping", "graph/ddbedm", f"{base.multiset:064x}"[:HEX_DIGITS],
        f"{new.multiset:064x}"[:HEX_DIGITS], f"{base.multiset:064x}"[:HEX_DIGITS])
    for key in KEYS:
        row("pred_lines_base_vs_sql", OLD[key], base.preds[OLD[key]], "", "")
        rows[-1][5] = "yes" if base.preds[OLD[key]] == expected[key] else "no"
        rows[-1][4] = expected[key]
        row("pred_lines", OLD[key], base.preds[OLD[key]], new.preds[OLD[key]], 0)
        row("pred_lines", NEW[key], base.preds[NEW[key]], new.preds[NEW[key]], base.preds[OLD[key]])
    row("old_iri_lines_any_graph", "all graphs", base.old_anywhere, new.old_anywhere, 0)

    b_vocab, n_vocab = _vocab(base_stats), _vocab(new_stats)
    for key, (old_key, new_key) in STATS_KEYS.items():
        row("stats_ddbedm_vocab", old_key, b_vocab.get(old_key, 0), n_vocab.get(old_key, 0), 0)
        row("stats_ddbedm_vocab", new_key, b_vocab.get(new_key, 0), n_vocab.get(new_key, 0),
            b_vocab.get(old_key, 0))
    renamed = {k for pair in STATS_KEYS.values() for k in pair}
    other = sorted(k for k in set(b_vocab) | set(n_vocab) if k not in renamed and b_vocab.get(k) != n_vocab.get(k))
    row("stats_ddbedm_vocab_other_changed", ";".join(other) or "-", 0, len(other), 0)
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("--base-nq", "--new-nq", "--base-stats", "--new-stats", "--sql-csv", "--out"):
        parser.add_argument(name, type=Path, required=True)
    parser.add_argument("--base-label", required=True)
    parser.add_argument("--new-label", required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    for path in (args.base_nq, args.new_nq, args.base_stats, args.new_stats, args.sql_csv):
        if not path.is_file():
            print(f"ERROR: {path} not found", file=sys.stderr)
            return 1
    if args.out.exists() and not args.force:
        print(f"ERROR: {args.out} exists; pass --force to overwrite", file=sys.stderr)
        return 1
    if not args.out.parent.is_dir():
        print(f"ERROR: output folder {args.out.parent} does not exist", file=sys.stderr)
        return 1

    with open(args.base_stats, encoding="utf-8") as fh:
        base_stats = json.load(fh)
    with open(args.new_stats, encoding="utf-8") as fh:
        new_stats = json.load(fh)
    rows = build_rows(scan_run(args.base_nq, map_lines=True), scan_run(args.new_nq, map_lines=False),
                      base_stats, new_stats, sql_expected(args.sql_csv))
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
