"""oracle_prov_graph_size: oracle CSV for sprint-01 draft 39 `graph/prov size` (gemea #42).

Usage:   python -m transform.tools.oracle_prov_graph_size --base-dir BASE_RUN --new-dir NEW_RUN
             --profile-before BEFORE.csv --profile-after AFTER.csv [--stem items-all-goethe-faust]
             --base-label 8a05a75 --new-label <commit> --out draft39_oracle_<commit>_<date>.csv [--force]
         (run from scripts/)
Inputs:  two single-process transform run folders (--stats dispatch or full), at the base and on the branch, each
         with <stem>.nq and <stem>-stats.json; the prov_line_profile.py CSVs of the same input before (8a05a75
         emitter) and after (branch emitter).
Outputs: one CSV, columns measure, scope, <base-label>, <new-label>, expected, match; exit 0 when every row with an
         expectation matches, 1 when one does not or on an error, 2 on a usage error.
Deps:    Python 3.9+, standard library only.
Assumes: The expected graph/prov counts are the Goethe-Faust values in EXPECTED_AFTER and EXPECTED_BEFORE (EXPECTED_AFTER, EXPECTED_BEFORE);
         another input needs other values. graph/ddbedm and graph/mocho must be identical: line count, SHA-256 of
         the lines in file order, and an order-free multiset hash. Duplicates in graph/prov are counted with 8-byte
         line hashes (one set of the non-binary prov lines, about 0.6 M for Goethe-Faust). The stats blocks records
         and triples are compared without config paths and without the graph/prov triple counts; dispatch without
         the draft 39 counters. The prov_iri_skipped_* counters are recorded, not asserted.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from .oracle_werk_staging_dates import die, without_paths, write_csv

GRAPH_BASE = "https://gemea.ise.fiz-karlsruhe.de/graph/"
API = "<https://api.deutsche-digitale-bibliothek.de/2/"
SOURCE_RECORD_PREDICATES = {"<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>",
                            "<http://purl.org/dc/terms/isPartOf>", "<http://purl.org/dc/terms/conformsTo>"}
PROV_COUNTERS = ("prov_iri_skipped_href", "prov_iri_skipped_provider_uri", "prov_iri_skipped_rights",
                 "prov_iri_skipped_local_pathname", "prov_source_multi_dataset", "prov_dataset_multi_type")
MULTISET_MOD = 1 << 64

# Goethe-Faust: profile key → expected count after the fix
EXPECTED_AFTER = {
    "part_predicate:cho:type": 0, "part_predicate:cho:wasDerivedFrom": 115_432,
    "part_predicate:cho:isPartOf": 115_408, "part_predicate:edm_set:type": 501,
    "part_predicate:cho:references": 54_747, "part_predicate:cho:hasVersion": 0,
    "part_predicate:source_record:type": 65_690, "part_predicate:source_record:conformsTo": 65_690,
    "part_predicate:source_record:isPartOf": 65_694, "part:graph_level": 2,
}
# "before" values
EXPECTED_BEFORE = {"part_predicate:cho:type": 115_432, "part_predicate:cho:references": 115_432,
                   "part_predicate:source_record:type": 115_432}
EXPECTED_MULTI_DATASET = 4


def graph_of(line: str) -> str:
    """The local name of a line's named graph (ddbedm, mocho, prov, …); '' if none."""
    end = line.rfind("> .")
    start = line.rfind(f"<{GRAPH_BASE}", 0, end)
    return line[start + len(GRAPH_BASE) + 1:end] if start >= 0 and end > start else ""


def is_binary(line: str) -> bool:
    """A binary line: on a source-record subject, not type, isPartOf or conformsTo (draft 39 rule 2)."""
    subject, predicate = line.split(" ", 2)[:2]
    return subject.startswith(API) and predicate not in SOURCE_RECORD_PREDICATES


def graph_measures(nq: Path, *, prov_duplicates: bool) -> dict[str, Any]:
    """Per graph: lines, ordered SHA-256 and multiset hash; with prov_duplicates also the repeated non-binary lines."""
    ordered: dict[str, Any] = {}
    multiset: dict[str, int] = {}
    lines: dict[str, int] = {}
    seen: set[bytes] = set()
    duplicates = 0
    with open(nq, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.rstrip("\n")
            if not line:
                continue
            graph = graph_of(line)
            data = line.encode("utf-8")
            ordered.setdefault(graph, hashlib.sha256()).update(data + b"\n")
            digest = hashlib.blake2b(data, digest_size=8).digest()
            multiset[graph] = (multiset.get(graph, 0) + int.from_bytes(digest, "big")) % MULTISET_MOD
            lines[graph] = lines.get(graph, 0) + 1
            if prov_duplicates and graph == "prov" and not is_binary(line):
                if digest in seen:
                    duplicates += 1
                else:
                    seen.add(digest)
    return {"lines": lines, "ordered": {g: h.hexdigest()[:16] for g, h in ordered.items()},
            "multiset": {g: f"{v:016x}" for g, v in multiset.items()}, "prov_duplicates": duplicates}


def read_profile(path: Path) -> dict[str, dict[str, str]]:
    """prov_line_profile.py CSV keyed by kind:key."""
    with open(path, encoding="utf-8", newline="") as fh:
        return {f"{r['kind']}:{r['key']}": r for r in csv.DictReader(fh)}


def comparable(stats: dict[str, Any]) -> dict[str, Any]:
    """Stats without config paths, graph/prov triple counts and the draft 39 counters."""
    out = without_paths(stats)
    dispatch = out.get("dispatch")
    if isinstance(dispatch, dict):
        for key in PROV_COUNTERS:
            dispatch.pop(key, None)
    triples = out.get("triples")
    if isinstance(triples, dict):
        triples.pop("total", None)
        by_graph = triples.get("by_graph")
        if isinstance(by_graph, dict):
            by_graph.pop("prov", None)
    return out


def oracle_rows(base: dict[str, Any], new: dict[str, Any], before: dict[str, dict[str, str]],
                after: dict[str, dict[str, str]], base_stats: dict[str, Any],
                new_stats: dict[str, Any]) -> list[dict[str, object]]:
    """The oracle rows; match is "yes"/"no" where an expectation exists, else ""."""
    rows: list[dict[str, object]] = []

    def add(measure: str, scope: str, base_value: object, new_value: object, want: object = "") -> None:
        match = "" if want == "" else ("yes" if new_value == want else "no")
        rows.append({"measure": measure, "scope": scope, "base": base_value, "new": new_value,
                     "expected": want, "match": match})

    def profile_value(table: dict[str, dict[str, str]], key: str, column: str = "lines") -> int:
        return int(table[key][column]) if key in table and table[key][column] != "" else 0

    for graph in ("ddbedm", "mocho"):
        for measure in ("lines", "ordered", "multiset"):
            b, n = base[measure].get(graph), new[measure].get(graph)
            add(f"{graph}.{measure}", f"graph/{graph}, .nq run output", b, n, b)
    add("prov.lines", "graph/prov, .nq run output; expected = profile after", base["lines"].get("prov"),
        new["lines"].get("prov"), profile_value(after, "summary:lines"))
    add("prov.lines_before_profile", "graph/prov, .nq base run; expected = profile before", "",
        base["lines"].get("prov"), profile_value(before, "summary:lines"))
    for key, want in EXPECTED_AFTER.items():
        b = profile_value(before, key)
        add(key, "prov_line_profile, single-process", b, profile_value(after, key), want)
        if key in EXPECTED_BEFORE:
            add(f"{key} (before)", "prov_line_profile of 8a05a75", "", b, EXPECTED_BEFORE[key])
    add("part:edm_set nodes", "distinct edm-set subjects = edm_set:type lines", "",
        profile_value(after, "part_predicate:edm_set:type"), 501)
    within = profile_value(before, "summary:duplicate_lines_within_record")
    add("part:binaries", "lines; expected = before − within-record duplicates (rule 2)",
        profile_value(before, "part:binaries"), profile_value(after, "part:binaries"),
        profile_value(before, "part:binaries") - within)
    add("part:binaries distinct", "distinct binary lines across records; expected = before",
        profile_value(before, "part:binaries", "distinct_lines"),
        profile_value(after, "part:binaries", "distinct_lines"),
        profile_value(before, "part:binaries", "distinct_lines"))
    for key in sorted(k for k in after if k.startswith("part_predicate:binaries:")):
        add(key, "binary lines per predicate (measured)", profile_value(before, key), profile_value(after, key))
    add("summary:duplicate_lines_within_record", "prov_line_profile", within,
        profile_value(after, "summary:duplicate_lines_within_record"), 0)
    add("prov.duplicates_outside_binaries", "repeated graph/prov lines in the .nq, binary lines excluded",
        "", new["prov_duplicates"], 0)
    dispatch = new_stats.get("dispatch", {})
    add("dispatch.prov_source_multi_dataset", "run stats", "",
        dispatch.get("prov_source_multi_dataset"), EXPECTED_MULTI_DATASET)
    for key in PROV_COUNTERS:
        if key != "prov_source_multi_dataset":
            add(f"dispatch.{key}", "run stats (recorded, not asserted)", "", dispatch.get(key))
    base_cmp, new_cmp = comparable(base_stats), comparable(new_stats)
    for block in ("records", "triples", "dispatch"):
        same = "same" if base_cmp.get(block) == new_cmp.get(block) else "differs"
        add(f"stats.{block}", "run stats block, parsed JSON, paths, graph/prov triple counts and draft 39 counters "
            "ignored", "", same, "same")
    return rows


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("--base-dir", type=Path, required=True)
    parser.add_argument("--new-dir", type=Path, required=True)
    parser.add_argument("--profile-before", type=Path, required=True)
    parser.add_argument("--profile-after", type=Path, required=True)
    parser.add_argument("--stem", default="items-all-goethe-faust")
    parser.add_argument("--base-label", required=True)
    parser.add_argument("--new-label", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--force", action="store_true", help="overwrite --out if it exists")
    return parser.parse_args(argv)


def preflight(args: argparse.Namespace) -> None:
    """Inputs exist, the output folder exists, the output is not overwritten unasked."""
    paths = [d / f"{args.stem}{suffix}" for d in (args.base_dir, args.new_dir) for suffix in (".nq", "-stats.json")]
    for path in [*paths, args.profile_before, args.profile_after]:
        if not path.is_file():
            die(f"{path} not found (check the run folders, --stem and the profile CSVs)")
    if not args.out.parent.is_dir():
        die(f"{args.out.parent} does not exist (create it or pick another --out)")
    if args.out.exists() and not args.force:
        die(f"{args.out} exists (pass --force to overwrite)")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    preflight(args)
    stats = [json.loads((d / f"{args.stem}-stats.json").read_text(encoding="utf-8"))
             for d in (args.base_dir, args.new_dir)]
    rows = oracle_rows(graph_measures(args.base_dir / f"{args.stem}.nq", prov_duplicates=False),
                       graph_measures(args.new_dir / f"{args.stem}.nq", prov_duplicates=True),
                       read_profile(args.profile_before), read_profile(args.profile_after), stats[0], stats[1])
    write_csv(rows, args.out, args.base_label, args.new_label)
    failed = [f"{r['measure']} ({r['scope']})" for r in rows if r["match"] == "no"]
    for item in failed:
        print(f"MISMATCH: {item}", file=sys.stderr)
    print(f"{len(rows)} rows → {args.out}; {len(failed)} mismatches")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
