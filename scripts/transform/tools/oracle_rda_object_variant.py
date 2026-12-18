"""oracle_rda_object_variant: oracle CSV for sprint-01 draft 28 (RDA object variants for IRI objects, gemea #31).

Usage:   python -m transform.tools.oracle_rda_object_variant --base-nq BASE.nq --new-nq NEW.nq
             --base-stats BASE-stats.json --new-stats NEW-stats.json --conflict-min 170 --conflict-max 175
             --base-label 0dd6149 --new-label <commit> --out draft28_oracle_<commit>_<date>.csv [--force]
         (run from scripts/)
Inputs:  two transform runs (.nq and -stats.json), one at the branch base and one with draft 28; the spec's range for
         agent_roles.pairs_role_wins_conflict (§D).
Outputs: one CSV, columns measure, scope, <base-label>, <new-label>, expected, match; exit 0 when every row with an
         expectation matches, 1 when one does not or on an error, 2 on a usage error.
Deps:    Python 3.9+, standard library only (and the transform package for the variant rule).
Assumes: N-Quads lines end in "<graph> ."; IRIs hold no blank. The spec's mapping (§D), applied to the base: a
         canonical RDA element property with an IRI object becomes its object variant, every other line is kept.
         graph/mocho is compared as a line multiset by an order-free hash (sum of the lines' SHA-256 values mod 2^256).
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

from transform.emitters import rda_object_variant

GRAPH_BASE = "https://gemea.ise.fiz-karlsruhe.de/graph/"
GRAPHS = tuple(f"<{GRAPH_BASE}{name}>" for name in ("ddbedm", "mocho", "prov"))
GRAPH_MOCHO = GRAPHS[1]
RDA = "http://rdaregistry.info/Elements/"
MOD = 1 << 256
HEX_DIGITS = 16
# stats the spec lets change: the new counter, the role conflict count, the per-predicate counts
STATS_CHANGING = ("dispatch/rda_object_variant", "records/agent_roles/pairs_role_wins_conflict",
                  "records/agent_roles/dispatch", "mocho_vocab")
STATS_SKIP = ("run",)
STATS_SKIP_PATHS = ("records/agent_roles/lookup",)


@dataclass
class RunScan:
    """Per-graph lines and hashes; RDA predicate counts by object kind; graph/mocho multiset hash."""

    lines: Counter[str] = field(default_factory=Counter)
    hashes: dict[str, Any] = field(default_factory=dict)
    rda: Counter[tuple[str, str]] = field(default_factory=Counter)   # (predicate IRI, "iri" | "literal")
    mapped: int = 0           # base lines the mapping rewrote
    multiset: int = 0

    def sha(self, graph: str) -> str:
        h = self.hashes.get(graph)
        return h.hexdigest()[:HEX_DIGITS] if h is not None else ""


def scan_run(path: Path, map_lines: bool) -> RunScan:
    """Stream one .nq file; with map_lines, graph/mocho lines are mapped as the spec says before hashing."""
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
            subject, pred_nt, rest = body.split(" ", 2)
            pred = pred_nt[1:-1]
            is_iri = rest.startswith("<")
            if pred.startswith(RDA):
                scan.rda[(pred, "iri" if is_iri else "literal")] += 1
            if map_lines and is_iri:
                variant = rda_object_variant(pred)
                if variant != pred:
                    body = f"{subject} <{variant}> {rest}"
                    scan.mapped += 1
            digest = hashlib.sha256(body.encode("utf-8")).digest()
            scan.multiset = (scan.multiset + int.from_bytes(digest, "big")) % MOD
    return scan


def stats_diff(base: Any, new: Any, path: str = "") -> list[str]:
    """Paths of the stats values that differ (STATS_SKIP top-level keys and STATS_SKIP_PATHS left out)."""
    if path in STATS_SKIP_PATHS:
        return []
    if not (isinstance(base, dict) and isinstance(new, dict)):
        return [] if base == new else [path]
    out: list[str] = []
    for key in sorted(set(base) | set(new)):
        if not path and key in STATS_SKIP:
            continue
        out += stats_diff(base.get(key), new.get(key), f"{path}/{key}" if path else key)
    return out


def _get(stats: dict[str, Any], path: str) -> Any:
    node: Any = stats
    for key in path.split("/"):
        node = node.get(key) if isinstance(node, dict) else None
    return node


def build_rows(base: RunScan, new: RunScan, base_stats: dict[str, Any], new_stats: dict[str, Any],
               conflict_range: tuple[int, int]) -> list[list[Any]]:
    """The oracle rows: measure, scope, base, new, expected, match."""
    rows: list[list[Any]] = []

    def row(measure: str, scope: str, b: Any, n: Any, exp: Any = "", ok: bool | None = None) -> None:
        if ok is None:
            ok = None if exp == "" else str(n) == str(exp)
        rows.append([measure, scope, b, n, exp, "" if ok is None else ("yes" if ok else "no")])

    for graph in GRAPHS:
        exp = "" if graph == GRAPH_MOCHO else base.sha(graph)
        row("lines", graph, base.lines[graph], new.lines[graph], base.lines[graph])
        row("sha256_ordered", graph, base.sha(graph), new.sha(graph), exp)
    row("mocho_multiset_after_mapping", "graph/mocho", f"{base.multiset:064x}"[:HEX_DIGITS],
        f"{new.multiset:064x}"[:HEX_DIGITS], f"{base.multiset:064x}"[:HEX_DIGITS])
    row("mocho_lines_mapped", "base canonical RDA with IRI object", base.mapped, "")

    canonical_iri_new = sum(n for (p, kind), n in new.rda.items() if kind == "iri" and rda_object_variant(p) != p)
    row("rda_canonical_with_iri_object", "graph/mocho", base.mapped, canonical_iri_new, 0)
    for pred, kind in sorted(set(base.rda) | set(new.rda)):
        if base.rda[(pred, kind)] == new.rda[(pred, kind)]:
            continue
        expected = base.rda[(pred, kind)]
        if kind == "iri":
            if rda_object_variant(pred) != pred:
                expected = 0
            elif "/object/" in pred:
                canonical = pred.replace("/object/", "/", 1)
                expected = base.rda[(pred, kind)] + base.rda[(canonical, kind)]
        row("rda_lines", f"{pred} ({kind})", base.rda[(pred, kind)], new.rda[(pred, kind)], expected)

    counter = _get(new_stats, "dispatch/rda_object_variant")
    row("dispatch.rda_object_variant", "lines rewritten", "", counter, base.mapped)
    for path in ("dispatch/dc_agent_iri_rerouted", "dispatch/gnd_scheme_duplicate_dropped",
                 "dispatch/gnd_scheme_rewritten"):
        row("stats", path, _get(base_stats, path), _get(new_stats, path), _get(base_stats, path))
    low, high = conflict_range
    b_conf = _get(base_stats, "records/agent_roles/pairs_role_wins_conflict")
    n_conf = _get(new_stats, "records/agent_roles/pairs_role_wins_conflict")
    row("stats", "records/agent_roles/pairs_role_wins_conflict", b_conf, n_conf, f"{low}..{high}",
        ok=isinstance(n_conf, int) and low <= n_conf <= high)
    outside = [d for d in stats_diff(base_stats, new_stats) if not d.startswith(STATS_CHANGING)]
    row("stats_paths_changed_outside_spec", ";".join(outside) or "-", 0, len(outside), 0)
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("--base-nq", "--new-nq", "--base-stats", "--new-stats", "--out"):
        parser.add_argument(name, type=Path, required=True)
    parser.add_argument("--conflict-min", type=int, required=True)
    parser.add_argument("--conflict-max", type=int, required=True)
    parser.add_argument("--base-label", required=True)
    parser.add_argument("--new-label", required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    for path in (args.base_nq, args.new_nq, args.base_stats, args.new_stats):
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
                      base_stats, new_stats, (args.conflict_min, args.conflict_max))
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
