"""oracle_ddbedm_text: oracle CSV for sprint-01 draft 42 (graph/ddbedm keeps the $ text next to a resource, gemea #50).

Usage:   python -m transform.tools.oracle_ddbedm_text --base-nq BASE.nq --new-nq NEW.nq --new-stats NEW-stats.json
             --bounds-csv resource_and_text_values_<date>.csv
             --base-report BASE/shacl-report-ddbedm.ttl.gz --new-report NEW/shacl-report-ddbedm.ttl.gz
             --expect-before 55 --expect-after 34 --base-label 1307876 --new-label <commit>
             --out draft42_oracle_<commit>_<date>.csv [--force]
         (run from scripts/)
Inputs:  two transform runs (.nq; -stats.json of the new one), at the branch base and with draft 42; the CSV of the
         saved query resource_and_text_values.sql over the same corpus (rows with an empty sector = all sectors);
         the SHACL reports of validate_records.py on graph/ddbedm of both runs (N-Triples, gzip).
Outputs: one CSV, columns measure, scope, <base-label>, <new-label>, expected, match; exit 0 when every row with an
         expectation matches, 1 when one does not or on an error, 2 on a usage error.
Deps:    Python 3.9+, standard library only.
Assumes: N-Quads lines end in "<graph> ."; both runs list records in the same order (same input). Spec checks:
         graph/mocho and graph/prov byte-identical; every base graph/ddbedm line kept, in order, and every added
         line a literal, one per counted value; ddbedm_text_with_resource per ProvidedCHO key between the CSV's
         n_own_text_certain and n_with_resource, 0 for keys the CSV does not list; the DDBEDM-14 agent case
         (sourceShape ...#DDBEDM-14, warning) goes from --expect-before to --expect-after records, none new.
         Memory: the .nq files are streamed; the reports keep only the DDBEDM-14 result nodes.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

GRAPH_BASE = "https://gemea.ise.fiz-karlsruhe.de/graph/"
GRAPH_DDBEDM = "<" + GRAPH_BASE + "ddbedm>"
SAME_GRAPHS = ("<" + GRAPH_BASE + "mocho>", "<" + GRAPH_BASE + "prov>")
AGENT_SHAPE = "<https://gemea.ise.fiz-karlsruhe.de/shapes/quality#DDBEDM-14>"
SH = "http://www.w3.org/ns/shacl#"
P_SHAPE = f"<{SH}sourceShape>"
P_SEVERITY = f"<{SH}resultSeverity>"
P_SOURCE = "<http://purl.org/dc/terms/source>"
WARNING = f"<{SH}Warning>"
HEX_DIGITS = 16


def die(message: str, code: int = 1) -> None:
    """Print an error and exit."""
    print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(code)


def graph_of(line: str) -> str:
    """The graph term of one N-Quads line (the last term before the final ' .')."""
    if not line.endswith(" ."):
        raise ValueError(f"not an N-Quads line: {line[:80]!r}")
    return line[:-2].rsplit(" ", 1)[1]


def object_is_literal(line: str) -> bool:
    """True if the object of one N-Quads line is a literal."""
    return line.split(" ", 2)[2].startswith('"')


def read_lines(path: Path) -> Iterator[str]:
    """The non-empty lines of a file, streamed, without the newline."""
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.rstrip("\n")
            if line:
                yield line


def graph_digests(lines: Iterable[str]) -> dict[str, tuple[int, str]]:
    """(line count, SHA-256 of the lines in order, first 16 hex digits) per graph."""
    counts: dict[str, int] = {}
    hashes: dict[str, Any] = {}
    for line in lines:
        graph = graph_of(line)
        counts[graph] = counts.get(graph, 0) + 1
        hashes.setdefault(graph, hashlib.sha256()).update(line.encode("utf-8") + b"\n")
    return {g: (counts[g], hashes[g].hexdigest()[:HEX_DIGITS]) for g in counts}


def ddbedm_additions(base: Iterable[str], new: Iterable[str]) -> tuple[bool, int, int]:
    """Walk the graph/ddbedm lines of both runs: (every base line kept in order, lines added, added literals)."""
    base_iter = (line for line in base if graph_of(line) == GRAPH_DDBEDM)
    pending = next(base_iter, None)
    added = added_literals = 0
    for line in new:
        if graph_of(line) != GRAPH_DDBEDM:
            continue
        if line == pending:
            pending = next(base_iter, None)
            continue
        added += 1
        added_literals += object_is_literal(line)
    return pending is None, added, added_literals


def agent_case_records(path: Path) -> set[str]:
    """Records (dcterms:source) of the DDBEDM-14 agent-case warnings in one gzipped N-Triples report."""
    shape: dict[str, str] = {}
    severity: dict[str, str] = {}
    source: dict[str, str] = {}
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for raw in f:
            parts = raw.rstrip("\n").split(" ", 2)
            if len(parts) < 3 or parts[1] not in (P_SHAPE, P_SEVERITY, P_SOURCE):
                continue
            obj = parts[2].removesuffix(" .")
            {P_SHAPE: shape, P_SEVERITY: severity, P_SOURCE: source}[parts[1]][parts[0]] = obj
    return {source[node] for node, s in shape.items()
            if s == AGENT_SHAPE and severity.get(node) == WARNING and node in source}


def read_bounds(path: Path) -> dict[str, tuple[int, int]]:
    """(n_own_text_certain, n_with_resource) per ProvidedCHO property, all-sector rows only."""
    with open(path, encoding="utf-8", newline="") as f:
        return {f"ProvidedCHO.{row['property']}": (int(row["n_own_text_certain"]), int(row["n_with_resource"]))
                for row in csv.DictReader(f) if not row["sector"] and row["class"] == "ProvidedCHO"}


class Rows:
    """Collects oracle rows; match is yes/no where an expectation exists."""

    def __init__(self) -> None:
        self.rows: list[list[object]] = []

    def add(self, measure: str, scope: str, base: object, new: object, expected: object = "",
            ok: bool | None = None) -> None:
        if ok is None and expected != "":
            ok = new == expected
        self.rows.append([measure, scope, base, new, expected, "" if ok is None else ("yes" if ok else "no")])


def build_rows(args: argparse.Namespace) -> Rows:
    """All oracle rows of the spec's §D."""
    rows = Rows()
    stats = json.loads(args.new_stats.read_text(encoding="utf-8"))
    kept: dict[str, int] = stats.get("ddbedm_text_with_resource", {})
    base_digests = graph_digests(read_lines(args.base_nq))
    new_digests = graph_digests(read_lines(args.new_nq))
    for graph in sorted(set(base_digests) | set(new_digests)):
        (b_lines, b_hash), (n_lines, n_hash) = base_digests.get(graph, (0, "")), new_digests.get(graph, (0, ""))
        if graph == GRAPH_DDBEDM:
            rows.add("lines", graph + "; expected base + kept texts", b_lines, n_lines, b_lines + sum(kept.values()))
            rows.add("sha256_16_ordered", graph, b_hash, n_hash)
        else:
            rows.add("lines", graph, b_lines, n_lines, b_lines)
            rows.add("sha256_16_ordered", graph, b_hash, n_hash, b_hash)
    in_order, added, literals = ddbedm_additions(read_lines(args.base_nq), read_lines(args.new_nq))
    rows.add("base_lines_kept_in_order", GRAPH_DDBEDM, "", "yes" if in_order else "no", "yes")
    rows.add("added_lines", GRAPH_DDBEDM + "; expected = kept texts", "", added, sum(kept.values()))
    rows.add("added_literals", GRAPH_DDBEDM + "; expected = added lines", "", literals, added)

    bounds = read_bounds(args.bounds_csv)
    for key in sorted(set(bounds) | set(kept)):
        low, high = bounds.get(key, (0, 0))
        n = kept.get(key, 0)
        rows.add(f"ddbedm_text_with_resource {key}", "run stats; SQL n_own_text_certain..n_with_resource",
                 "", n, f"{low}..{high}", low <= n <= high)

    before = agent_case_records(args.base_report)
    after = agent_case_records(args.new_report)
    scope = "SHACL DDBEDM-14 agent case (warning), records"
    rows.add("ddbedm14_agent_records", scope, len(before), len(after), args.expect_after,
             len(before) == args.expect_before and len(after) == args.expect_after)
    rows.add("ddbedm14_agent_records_new", scope + " not flagged at the base", "", len(after - before), 0)
    rows.add("ddbedm14_agent_records_passing", scope + " flagged at the base only", "", len(before - after),
             args.expect_before - args.expect_after)
    return rows


def write_csv(rows: Rows, out: Path, base_label: str, new_label: str) -> None:
    """Write the rows with the run labels as column names, via a .tmp file."""
    tmp = out.with_suffix(out.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["measure", "scope", base_label, new_label, "expected", "match"])
        writer.writerows(rows.rows)
    tmp.replace(out)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    for name in ("--base-nq", "--new-nq", "--new-stats", "--bounds-csv", "--base-report", "--new-report", "--out"):
        parser.add_argument(name, type=Path, required=True)
    parser.add_argument("--expect-before", type=int, required=True)
    parser.add_argument("--expect-after", type=int, required=True)
    parser.add_argument("--base-label", required=True)
    parser.add_argument("--new-label", required=True)
    parser.add_argument("--force", action="store_true", help="overwrite --out if it exists")
    return parser.parse_args(argv)


def preflight(args: argparse.Namespace) -> None:
    """Inputs exist, the output folder exists, the output is not overwritten unasked."""
    for path in (args.base_nq, args.new_nq, args.new_stats, args.bounds_csv, args.base_report, args.new_report):
        if not path.is_file():
            die(f"{path} not found (check the run folders, the SHACL run and the query CSV)")
    if not args.out.parent.is_dir():
        die(f"{args.out.parent} does not exist (create it or pick another --out)")
    if args.out.exists() and not args.force:
        die(f"{args.out} exists (pass --force to overwrite)")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    preflight(args)
    rows = build_rows(args)
    write_csv(rows, args.out, args.base_label, args.new_label)
    failed = [f"{r[0]} ({r[1]})" for r in rows.rows if r[5] == "no"]
    for item in failed:
        print(f"MISMATCH: {item}", file=sys.stderr)
    print(f"{len(rows.rows)} rows → {args.out}; {len(failed)} mismatches")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
