"""oracle_audio_speech: oracle CSV for sprint-01 draft 33 (speech subject overrides mo:MusicalManifestation).

Usage:   python -m transform.tools.oracle_audio_speech --base-nq BASE.nq --new-nq NEW.nq
             --base-stats BASE-stats.json --new-stats NEW-stats.json
             --sql-csv audio_speech_override_candidates_<date>.csv
             --base-label f23de69 --new-label <commit> --out draft33_oracle_<commit>_<date>.csv [--force]
         (run from scripts/)
Inputs:  two transform runs (.nq and -stats.json, --stats dispatch or full), one at the branch base and one with
         draft 33; the CSV of the saved query audio_speech_override_candidates.sql over the same corpus (its rows
         with term "(any)" give the expected number of overridden records).
Outputs: one CSV, columns measure, scope, <base-label>, <new-label>, expected, match; exit 0 when every row with an
         expectation matches, 1 when one does not or on an error, 2 on a usage error.
Deps:    Python 3.9+, standard library only.
Assumes: N-Quads lines end in "<graph> ."; every line is hashed as written. Per graph: line count, SHA-256 of the
         lines in file order (first 16 hex digits) and an order-free multiset hash (sum of the lines' SHA-256 mod
         2^256, first 16 hex digits). graph/mocho is also digested without its rdf:type lines, and its rdf:type lines
         are counted per (subject, class) so the changed ones can be listed. Memory: one counter of the rdf:type
         lines of graph/mocho (about one per record and class), nothing else is kept.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

GRAPH_MOCHO = "<https://gemea.ise.fiz-karlsruhe.de/graph/mocho>"
MOCHO_WITHOUT_TYPES = GRAPH_MOCHO + " without rdf:type lines"
RDF_TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
MO_MANI = "<http://purl.org/ontology/mo/MusicalManifestation>"
ACO_AUDIO = "<https://w3id.org/ac-ontology/aco#AudioManifestation>"
CURIES = {MO_MANI: "mo:MusicalManifestation", ACO_AUDIO: "aco:AudioManifestation"}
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
        return str(self.ordered.hexdigest())[:HEX_DIGITS]

    def multiset_hex(self) -> str:
        return f"{self.multiset:064x}"[:HEX_DIGITS]


@dataclass
class RunDigest:
    """Digests per graph and the rdf:type lines of graph/mocho as (subject, class) counts."""

    graphs: dict[str, GraphDigest]
    mocho_types: Counter[tuple[str, str]]


def die(message: str, code: int = 1) -> None:
    """Print an error and exit."""
    print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(code)


def split_quad(line: str) -> tuple[str, str, str, str]:
    """Subject, predicate, object and graph term of one N-Quads line (the object may hold blanks)."""
    if not line.endswith(" ."):
        raise ValueError(f"not an N-Quads line: {line[:80]!r}")
    body, graph = line[:-2].rsplit(" ", 1)
    subject, predicate, obj = body.split(" ", 2)
    return subject, predicate, obj, graph


def digest_lines(lines: Iterable[str]) -> RunDigest:
    """Digest every line per graph; graph/mocho also without its rdf:type lines, which are counted instead."""
    graphs: dict[str, GraphDigest] = defaultdict(GraphDigest)
    mocho_types: Counter[tuple[str, str]] = Counter()
    for raw in lines:
        line = raw.rstrip("\n")
        if not line:
            continue
        subject, predicate, obj, graph = split_quad(line)
        graphs[graph].add(line)
        if graph != GRAPH_MOCHO:
            continue
        if predicate == RDF_TYPE:
            mocho_types[(subject, obj)] += 1
        else:
            graphs[MOCHO_WITHOUT_TYPES].add(line)
    return RunDigest(dict(graphs), mocho_types)


def digest_file(path: Path) -> RunDigest:
    """digest_lines over a file, streamed."""
    with open(path, encoding="utf-8") as f:
        return digest_lines(f)


def read_expected_overrides(path: Path) -> int:
    """Sum of n_records over the "(any)" rows of the saved query's CSV (one per sector)."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = [row for row in csv.DictReader(f) if row["term"] == "(any)"]
    if not rows:
        raise ValueError(f"{path}: no row with term '(any)'")
    return sum(int(row["n_records"]) for row in rows)


def type_changes(base: Counter[tuple[str, str]], new: Counter[tuple[str, str]]) -> tuple[Counter[tuple[str, str]],
                                                                                          Counter[tuple[str, str]]]:
    """rdf:type (subject, class) pairs only in the base run, and only in the new run."""
    return base - new, new - base


def overridden_subjects(removed: Counter[tuple[str, str]], added: Counter[tuple[str, str]]) -> list[str]:
    """Subjects that lost mo:MusicalManifestation and gained aco:AudioManifestation, sorted."""
    lost = {subject for subject, cls in removed if cls == MO_MANI}
    gained = {subject for subject, cls in added if cls == ACO_AUDIO}
    return sorted(lost & gained)


def class_uses(stats: dict[str, Any], curie: str) -> Any:
    """manifestation_classes count of one class in a run's stats, 0 when absent."""
    return stats.get("dispatch", {}).get("manifestation_classes", {}).get(curie, 0)


def oracle_rows(base: RunDigest, new: RunDigest, base_stats: dict[str, Any], new_stats: dict[str, Any],
                expected_overrides: int) -> list[dict[str, object]]:
    """The oracle rows; match is "yes"/"no" where an expectation exists, else ""."""
    rows: list[dict[str, object]] = []

    def add(measure: str, scope: str, base_value: object, new_value: object, want: object = "") -> None:
        match = "" if want == "" else ("yes" if new_value == want else "no")
        rows.append({"measure": measure, "scope": scope, "base": base_value, "new": new_value,
                     "expected": want, "match": match})

    override = new_stats.get("dispatch", {}).get("audio_speech_override")
    add("dispatch.audio_speech_override", "run stats; expected = SQL n_records of term (any)",
        base_stats.get("dispatch", {}).get("audio_speech_override", ""), override, expected_overrides)
    mo_base, aco_base = class_uses(base_stats, CURIES[MO_MANI]), class_uses(base_stats, CURIES[ACO_AUDIO])
    add("manifestation_classes." + CURIES[MO_MANI], "run stats; expected = base - overrides",
        mo_base, class_uses(new_stats, CURIES[MO_MANI]), mo_base - expected_overrides)
    add("manifestation_classes." + CURIES[ACO_AUDIO], "run stats; expected = base + overrides",
        aco_base, class_uses(new_stats, CURIES[ACO_AUDIO]), aco_base + expected_overrides)

    removed, added = type_changes(base.mocho_types, new.mocho_types)
    subjects = overridden_subjects(removed, added)
    add("mocho_type_lines_removed", "graph/mocho rdf:type lines only in base; expected = overrides",
        "", sum(removed.values()), expected_overrides)
    add("mocho_type_lines_added", "graph/mocho rdf:type lines only in new; expected = overrides",
        "", sum(added.values()), expected_overrides)
    add("mocho_type_lines_removed_not_mo", "removed rdf:type lines of another class", "",
        sum(n for (_s, cls), n in removed.items() if cls != MO_MANI), 0)
    add("mocho_type_lines_added_not_aco", "added rdf:type lines of another class", "",
        sum(n for (_s, cls), n in added.items() if cls != ACO_AUDIO), 0)
    add("overridden_subjects", "subjects mo → aco; expected = overrides", "", len(subjects), expected_overrides)
    add("overridden_subject_ids", "the subjects, ';'-joined (IRI path tail)", "",
        ";".join(s.strip("<>").rsplit("/", 1)[-1] for s in subjects))

    for graph in sorted(set(base.graphs) | set(new.graphs)):
        b, n = base.graphs.get(graph, GraphDigest()), new.graphs.get(graph, GraphDigest())
        same_expected = graph != GRAPH_MOCHO    # every graph but mocho (with its type lines) stays byte-identical
        add("lines", graph, b.lines, n.lines, b.lines if same_expected else "")
        add("sha256_16_ordered", graph, b.ordered_hex(), n.ordered_hex(), b.ordered_hex() if same_expected else "")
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
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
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
    try:
        expected = read_expected_overrides(args.sql_csv)
    except (KeyError, ValueError) as exc:
        die(f"{args.sql_csv}: {exc} (pass the CSV of audio_speech_override_candidates.sql)")
    rows = oracle_rows(digest_file(args.base_nq), digest_file(args.new_nq), base_stats, new_stats, expected)
    write_csv(rows, args.out, args.base_label, args.new_label)
    failed = [f"{r['measure']} ({r['scope']})" for r in rows if r["match"] == "no"]
    for item in failed:
        print(f"MISMATCH: {item}", file=sys.stderr)
    print(f"{len(rows)} rows → {args.out}; {len(failed)} mismatches")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
