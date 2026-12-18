"""oracle_dc_identifier_anyuri: oracle CSV for sprint-01 draft 32 §G (dc:identifier IRIs as xsd:anyURI literals).

Usage:   python -m transform.tools.oracle_dc_identifier_anyuri --base-dir BASE_RUN --new-dir NEW_RUN
             [--stem items-all-goethe-faust] [--expect-count 0]
             --base-label cbba3bb --new-label <commit> --out draft32g_oracle_<commit>_<date>.csv [--force]
         (run from scripts/)
Inputs:  two transform run folders (--stats dispatch or full), one at the branch base and one with the guard, each
         with <stem>.nq and <stem>-stats.json.
Outputs: one CSV, columns measure, scope, <base-label>, <new-label>, expected, match; exit 0 when every row with an
         expectation matches, 1 when one does not or on an error, 2 on a usage error.
Deps:    Python 3.9+, standard library only.
Assumes: --expect-count is the expected value of each guard counter (dispatch.dc_identifier_iri_as_anyuri, §G, and
         dispatch.dc_identifier_internal_id_as_literal, §H); 0 for Goethe-Faust, so the .nq files must be
         byte-identical (whole file, SHA-256 streamed). The stats blocks records, triples and dispatch are compared as
         parsed JSON, without config file paths and without the guard's counters.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .oracle_werk_staging_dates import die, file_digest, without_paths, write_csv

COUNTERS = ("dc_identifier_iri_as_anyuri", "dc_identifier_internal_id_as_literal")   # §G, §H
STATS_BLOCKS = ("records", "triples", "dispatch")


def comparable(stats: dict[str, Any]) -> dict[str, Any]:
    """The stats without config file paths and without the guard's counters."""
    copy = without_paths(stats)
    for counter in COUNTERS:
        copy.get("dispatch", {}).pop(counter, None)
    return copy


def oracle_rows(base_nq: tuple[int, str], new_nq: tuple[int, str], base_stats: dict[str, Any],
                new_stats: dict[str, Any], expect_count: int) -> list[dict[str, object]]:
    """The oracle rows; match is "yes"/"no" where an expectation exists, else ""."""
    rows: list[dict[str, object]] = []

    def add(measure: str, scope: str, base_value: object, new_value: object, want: object = "") -> None:
        match = "" if want == "" else ("yes" if new_value == want else "no")
        rows.append({"measure": measure, "scope": scope, "base": base_value, "new": new_value,
                     "expected": want, "match": match})

    for counter in COUNTERS:
        add(f"dispatch.{counter}", "run stats; expected = --expect-count", "",
            new_stats.get("dispatch", {}).get(counter), expect_count)
    identical = expect_count == 0   # no line changes, so every graph stays byte-identical
    add("nq_bytes", "whole .nq file (all graphs)", base_nq[0], new_nq[0], base_nq[0] if identical else "")
    add("nq_sha256_16", "whole .nq file (all graphs)", base_nq[1], new_nq[1], base_nq[1] if identical else "")
    base_cmp, new_cmp = comparable(base_stats), comparable(new_stats)
    for block in STATS_BLOCKS:
        same = "same" if base_cmp.get(block) == new_cmp.get(block) else "differs"
        add(f"stats.{block}", "run stats block, parsed JSON, config paths and the guard's counters ignored", "", same,
            "same" if identical else "")
    return rows


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("--base-dir", type=Path, required=True)
    parser.add_argument("--new-dir", type=Path, required=True)
    parser.add_argument("--stem", default="items-all-goethe-faust")
    parser.add_argument("--expect-count", type=int, default=0, help="expected dispatch counter (default 0)")
    parser.add_argument("--base-label", required=True)
    parser.add_argument("--new-label", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--force", action="store_true", help="overwrite --out if it exists")
    return parser.parse_args(argv)


def preflight(args: argparse.Namespace) -> None:
    """Inputs exist, the output folder exists, the output is not overwritten unasked."""
    for run_dir in (args.base_dir, args.new_dir):
        for name in (f"{args.stem}.nq", f"{args.stem}-stats.json"):
            if not (run_dir / name).is_file():
                die(f"{run_dir / name} not found (check the run folder and --stem)")
    if not args.out.parent.is_dir():
        die(f"{args.out.parent} does not exist (create it or pick another --out)")
    if args.out.exists() and not args.force:
        die(f"{args.out} exists (pass --force to overwrite)")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    preflight(args)
    stats = [json.loads((d / f"{args.stem}-stats.json").read_text(encoding="utf-8"))
             for d in (args.base_dir, args.new_dir)]
    rows = oracle_rows(file_digest(args.base_dir / f"{args.stem}.nq"), file_digest(args.new_dir / f"{args.stem}.nq"),
                       stats[0], stats[1], args.expect_count)
    write_csv(rows, args.out, args.base_label, args.new_label)
    failed = [f"{r['measure']} ({r['scope']})" for r in rows if r["match"] == "no"]
    for item in failed:
        print(f"MISMATCH: {item}", file=sys.stderr)
    print(f"{len(rows)} rows → {args.out}; {len(failed)} mismatches")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
