"""oracle_view_fields: oracle CSV for sprint-01 draft 51 (portal view fields "Ausgabe", "Erschienen in").

Usage:   python -m transform.tools.oracle_view_fields --base-nq BASE.nq --new-nq NEW.nq --new-stats NEW-stats.json
             --base-stats BASE-stats.json --sql-csv view_field_edition_part_of_<date>.csv
             --base-label 9dec6af --new-label <commit> --out draft51_oracle_<commit>_<date>.csv [--force]
         (run from scripts/)
Inputs:  two transform runs (.nq and -stats.json), one at the branch base and one with draft 51; the CSV of the
         saved query view_field_edition_part_of.sql over the same corpus.
Outputs: one CSV, columns measure, scope, <base-label>, <new-label>, expected, match; exit 0 when every row with an
         expectation matches, 1 when one does not or on an error, 2 on a usage error.
Deps:    Python 3.9+, standard library only.
Assumes: N-Quads lines end in "<graph> ."; every line is hashed as written. Per graph: line count, SHA-256 of the
         lines in file order (first 16 hex digits), and an order-free multiset hash (sum of the lines' SHA-256 mod
         2^256, first 16 hex digits), because graph/mocho line order is not byte-stable before lockstep 1307876.
         Memory stays bounded: the files are streamed, no line is kept.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

GRAPH_BASE = "https://gemea.ise.fiz-karlsruhe.de/graph/"
GRAPH_MOCHO = "<" + GRAPH_BASE + "mocho>"
VIEW_PREDICATES = {
    "view_edition": ("flex_bibl_005", "<http://rdaregistry.info/Elements/m/datatype/P30107>"),
    "view_part_of": ("flex_bibl_004", "<http://rdaregistry.info/Elements/m/datatype/P30020>"),
}
MOCHO_WITHOUT_VIEW = GRAPH_MOCHO + " without view-field lines"
STATS_KEYS = ("records", "values", "empty_skipped")
MODULUS = 2 ** 256
HEX_DIGITS = 16


@dataclass
class GraphDigest:
    """Running digest of the lines of one graph."""

    lines: int = 0
    ordered: Any = field(default_factory=hashlib.sha256)
    multiset: int = 0

    def add(self, line: str) -> None:
        data = line.encode("utf-8")
        self.lines += 1
        self.ordered.update(data + b"\n")
        self.multiset = (self.multiset + int.from_bytes(hashlib.sha256(data).digest(), "big")) % MODULUS

    def ordered_hex(self) -> str:
        return self.ordered.hexdigest()[:HEX_DIGITS]

    def multiset_hex(self) -> str:
        return f"{self.multiset:064x}"[:HEX_DIGITS]


def die(message: str, code: int = 1) -> None:
    """Print an error and exit."""
    print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(code)


def graph_of(line: str) -> str:
    """The graph term of one N-Quads line (the last term before the final ' .')."""
    if not line.endswith(" ."):
        raise ValueError(f"not an N-Quads line: {line[:80]!r}")
    return line[:-2].rsplit(" ", 1)[1]


def predicate_of(line: str) -> str:
    """The predicate term of one N-Quads line."""
    return line.split(" ", 2)[1]


def digest_lines(lines: Iterable[str]) -> tuple[dict[str, GraphDigest], dict[str, int], dict[str, int]]:
    """Digest per graph, plus mocho without the view lines; view lines and distinct subjects per stats key."""
    digests: dict[str, GraphDigest] = defaultdict(GraphDigest)
    view_lines: dict[str, int] = {stat: 0 for stat in VIEW_PREDICATES}
    subjects: dict[str, set[str]] = {stat: set() for stat in VIEW_PREDICATES}
    by_predicate = {pred: stat for stat, (_field, pred) in VIEW_PREDICATES.items()}
    for raw in lines:
        line = raw.rstrip("\n")
        if not line:
            continue
        graph = graph_of(line)
        digests[graph].add(line)
        stat = by_predicate.get(predicate_of(line)) if graph == GRAPH_MOCHO else None
        if stat is None:
            if graph == GRAPH_MOCHO:
                digests[MOCHO_WITHOUT_VIEW].add(line)
            continue
        view_lines[stat] += 1
        subjects[stat].add(line.split(" ", 1)[0])
    return dict(digests), view_lines, {stat: len(s) for stat, s in subjects.items()}


def digest_file(path: Path) -> tuple[dict[str, GraphDigest], dict[str, int], dict[str, int]]:
    """digest_lines over a file, streamed."""
    with open(path, encoding="utf-8") as f:
        return digest_lines(f)


def read_sql_expectations(path: Path) -> dict[str, dict[str, int]]:
    """records_written and values_written per field id from the saved query's CSV."""
    with open(path, encoding="utf-8", newline="") as f:
        return {row["field_key"]: {"records": int(row["records_written"]), "values": int(row["values_written"])}
                for row in csv.DictReader(f)}


def oracle_rows(base: tuple, new: tuple, base_stats: dict, new_stats: dict,
                expected: dict[str, dict[str, int]]) -> list[dict[str, object]]:
    """The oracle rows; match is "yes"/"no" where an expectation exists, else ""."""
    rows: list[dict[str, object]] = []

    def add(measure: str, scope: str, base_value: object, new_value: object, want: object = "") -> None:
        match = "" if want == "" else ("yes" if new_value == want else "no")
        rows.append({"measure": measure, "scope": scope, "base": base_value, "new": new_value,
                     "expected": want, "match": match})

    base_digests, _, _ = base
    new_digests, view_lines, view_subjects = new
    for stat, (field_id, pred) in VIEW_PREDICATES.items():
        stats = new_stats["records"].get(stat, {})
        want = expected.get(field_id, {})
        add(f"{stat}.records", f"run stats; SQL records_written {field_id}", "", stats.get("records"),
            want.get("records", ""))
        add(f"{stat}.values", f"run stats; SQL values_written {field_id}", "", stats.get("values"),
            want.get("values", ""))
        add(f"{stat}.empty_skipped", "run stats; spec: 0 in Goethe-Faust", "", stats.get("empty_skipped"), 0)
        add(f"{stat}.nq_lines", f"graph/mocho lines with {pred}", "", view_lines[stat], stats.get("values"))
        add(f"{stat}.nq_subjects", "distinct subjects of those lines", "", view_subjects[stat], stats.get("records"))
    base_mocho = base_stats["triples"]["by_graph"]["mocho"]
    new_mocho = new_stats["triples"]["by_graph"]["mocho"]
    added = sum(new_stats["records"].get(stat, {}).get("values", 0) for stat in VIEW_PREDICATES)
    add("triples_mocho", "run stats triples.by_graph.mocho; expected base + values", base_mocho, new_mocho,
        base_mocho + added)
    for graph in sorted(set(base_digests) | set(new_digests)):
        b, n = base_digests.get(graph, GraphDigest()), new_digests.get(graph, GraphDigest())
        same_expected = graph != GRAPH_MOCHO                 # every graph but mocho keeps its line set
        order_expected = graph not in (GRAPH_MOCHO, MOCHO_WITHOUT_VIEW)   # mocho order unstable at the base
        add("lines", graph, b.lines, n.lines, b.lines if same_expected else "")
        add("sha256_16_ordered", graph, b.ordered_hex(), n.ordered_hex(), b.ordered_hex() if order_expected else "")
        add("sha256_16_multiset", graph, b.multiset_hex(), n.multiset_hex(), b.multiset_hex() if same_expected else "")
    return rows


def write_csv(rows: list[dict[str, object]], out: Path, base_label: str, new_label: str) -> None:
    """Write the rows with the run labels as column names, via a .tmp file."""
    tmp = out.with_suffix(out.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["measure", "scope", base_label, new_label, "expected", "match"])
        for row in rows:
            writer.writerow([row["measure"], row["scope"], row["base"], row["new"], row["expected"], row["match"]])
    tmp.replace(out)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    for name in ("--base-nq", "--new-nq", "--base-stats", "--new-stats", "--sql-csv", "--out"):
        parser.add_argument(name, type=Path, required=True)
    parser.add_argument("--base-label", required=True)
    parser.add_argument("--new-label", required=True)
    parser.add_argument("--force", action="store_true", help="overwrite --out if it exists")
    return parser.parse_args(argv)


def preflight(args: argparse.Namespace) -> None:
    """Inputs exist, the output folder is writable, the output is not overwritten unasked."""
    for path in (args.base_nq, args.new_nq, args.base_stats, args.new_stats, args.sql_csv):
        if not path.is_file():
            die(f"{path} not found (check the run folder and the query CSV)")
    if not args.out.parent.is_dir():
        die(f"{args.out.parent} does not exist (create it or pick another --out)")
    if args.out.exists() and not args.force:
        die(f"{args.out} exists (pass --force to overwrite)")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    preflight(args)
    base_stats = json.loads(args.base_stats.read_text(encoding="utf-8"))
    new_stats = json.loads(args.new_stats.read_text(encoding="utf-8"))
    rows = oracle_rows(digest_file(args.base_nq), digest_file(args.new_nq), base_stats, new_stats,
                       read_sql_expectations(args.sql_csv))
    write_csv(rows, args.out, args.base_label, args.new_label)
    failed = [f"{r['measure']} ({r['scope']})" for r in rows if r["match"] == "no"]
    for item in failed:
        print(f"MISMATCH: {item}", file=sys.stderr)
    print(f"{len(rows)} rows → {args.out}; {len(failed)} mismatches")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
