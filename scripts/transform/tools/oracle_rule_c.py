"""oracle_rule_c: oracle CSV for sprint-01 draft 34 amendment 3 `rule C + narrow rule` (gemea #37).

Usage:   python -m transform.tools.oracle_rule_c --sim-csv sim_agent_label_rules_<date>.csv --base-dir BASE_RUN
             --new-dir NEW_RUN --base-label 05e4d11 --new-label <commit> --out DIR/draft34c_oracle_<commit>_<date>.csv
             [--force]   (run from scripts/)
Inputs:  the simulation CSV of sim/34-rules (one row per value in draft 34 scope, outcomes L and N); two transform
         output folders (<stem>.nq, <stem>-stats.json, <stem>-werk-staging.duckdb): the base run at 05e4d11
         without --agent-links, the fix run with --agent-uris.
Outputs: one CSV, columns measure, scope, base, new, expected, match: run-level checks, then one row per changed
         value (value_<obj_id>_<property>); exit 0 when every check matches, 1 on a mismatch or an error, 2 on a
         usage error.
Deps:    Python 3.9+, duckdb; transform.tools.oracle_subject_only (graph split, line diff, attribution).
Assumes: The expected changes are the simulation rows where L and N differ, with N's target. Per value: a removed
         graph/mocho CHO line with the L target (or the name literal when L kept a literal) and an added line with
         the N target (or the name literal when N keeps a literal); a rule C target the property already has adds
         no line (agent_resolved_duplicate). Agent-node lines are attributed by oracle_subject_only.attribute and
         may only name the L or N target of a changed value of their record.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

from transform.tools.oracle_subject_only import (
    G_DDBEDM,
    G_PROV,
    STEM,
    attribute,
    mocho_diff,
    split_graphs,
    werk_diff,
)

CHO_BASE = "<https://gemea.ise.fiz-karlsruhe.de/mocho/"
PROPS = ("creator", "contributor")


def expected_values(sim_csv: Path) -> tuple[list[dict[str, str]], dict[str, int], dict[str, int]]:
    """(rows where L and N differ, values in scope per property, rule_N counts) from the simulation CSV."""
    changed: list[dict[str, str]] = []
    scope: dict[str, int] = defaultdict(int)
    rules: dict[str, int] = defaultdict(int)
    with open(sim_csv, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            scope[row["property"]] += 1
            rules[row["rule_N"]] += 1
            if (row["outcome_L"], row["target_L"]) != (row["outcome_N"], row["target_N"]):
                changed.append(row)
    return changed, dict(scope), dict(rules)


def _object(line: str) -> str:
    return line.split(" ", 2)[2].rsplit(" ", 2)[0]


def check_value(row: dict[str, str], lines: list[tuple[str, str]], new_objects: set[str]) -> tuple[bool, str]:
    """Whether a record's changed lines show the L → N change of this value, and a short description.

    new_objects are the objects of the record's CHO lines in the new run: an N target must be one of them,
    added by this change or already there (a rule C duplicate).
    """
    cho = [(k, l) for k, l in lines if l.startswith(CHO_BASE)]
    removed = {_object(l) for k, l in cho if k == "removed"}
    added = {_object(l) for k, l in cho if k == "added"}
    literal = json.dumps(row["name"], ensure_ascii=False)
    has_literal = {o for o in removed | added if o.startswith(literal)}
    ok = True
    if row["target_L"]:
        ok &= f"<{row['target_L']}>" in removed
    else:
        ok &= any(o in removed for o in has_literal)
    if row["target_N"]:
        ok &= f"<{row['target_N']}>" in new_objects and f"<{row['target_N']}>" not in removed
    else:
        ok &= any(o in added for o in has_literal)
    desc = f"{row['target_L'] or 'literal'} -> {row['target_N'] or 'literal'} ({row['rule_N']})"
    return ok, desc


def node_iris_allowed(rows: list[dict[str, str]]) -> set[str]:
    """The L and N targets of a record's changed values, as N-Triples IRIs."""
    return {f"<{t}>" for r in rows for t in (r["target_L"], r["target_N"]) if t}


def build(args: argparse.Namespace, work: Path) -> list[list[Any]]:
    """The oracle rows."""
    changed, scope, rules = expected_values(args.sim_csv)
    b_hash, _ = split_graphs(args.base_dir / f"{STEM}.nq", work / "base-mocho.nq")
    n_hash, _ = split_graphs(args.new_dir / f"{STEM}.nq", work / "new-mocho.nq")
    diff = mocho_diff(work / "base-mocho.nq", work / "new-mocho.nq")
    by_record, unattributed = attribute(diff)
    werk = werk_diff(args.base_dir / f"{STEM}-werk-staging.duckdb", args.new_dir / f"{STEM}-werk-staging.duckdb")
    expected_records = {r["obj_id"] for r in changed}
    rows: list[list[Any]] = []

    def row(measure: str, scope_: str, base: Any, new: Any, exp: Any) -> None:
        rows.append([measure, scope_, base, new, exp, "" if exp == "" else ("yes" if str(new) == str(exp) else "no")])

    for graph in (G_DDBEDM, G_PROV):
        row("sha256_ordered", graph, b_hash.get(graph, ""), n_hash.get(graph, ""), b_hash.get(graph, ""))
    row("mocho_lines_removed", "graph/mocho", 0, sum(1 for k, _ in diff if k == "removed"), "")
    row("mocho_lines_added", "graph/mocho", 0, sum(1 for k, _ in diff if k == "added"), "")
    row("mocho_lines_unattributed", "graph/mocho", 0, len(unattributed), 0)
    row("values_changed_expected", "simulation L != N", 0, len(changed), 27)
    row("records_changed", "graph/mocho", 0, len(by_record), len(expected_records))
    row("records_changed_not_expected", "graph/mocho", 0, len(set(by_record) - expected_records), 0)
    row("records_expected_not_changed", "graph/mocho", 0, len(expected_records - set(by_record)), 0)
    row("records_werk_changed_not_expected", "werk_staging", 0, len(werk - expected_records), 0)
    row("records_werk_changed", "werk_staging", 0, len(werk), "")

    rows_by_record: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in changed:
        rows_by_record[r["obj_id"]].append(r)
    stray_nodes = 0
    for oid, lines in by_record.items():
        allowed = node_iris_allowed(rows_by_record.get(oid, []))
        stray_nodes += sum(1 for _, l in lines if not l.startswith(CHO_BASE) and l.split(" ", 1)[0] not in allowed)
    row("agent_node_lines_not_of_a_changed_link", "graph/mocho", 0, stray_nodes, 0)

    with open(args.base_dir / f"{STEM}-stats.json", encoding="utf-8") as fh:
        base_stats = json.load(fh)
    with open(args.new_dir / f"{STEM}-stats.json", encoding="utf-8") as fh:
        new_stats = json.load(fh)
    bl = (base_stats.get("records") or {}).get("agent_label") or {}
    nl = (new_stats.get("records") or {}).get("agent_label") or {}
    record_match = sum(v for k, v in nl.items() if k.startswith("record_match_"))
    match = sum(v for k, v in nl.items() if k.startswith("match_"))
    row("stats_record_match_sum", "agent_label", 0, record_match, rules.get("C", 0))
    row("stats_match_sum", "agent_label", sum(v for k, v in bl.items() if k.startswith("match_")), match,
        rules.get("label", 0))
    row("stats_record_tie_sum", "agent_label", 0, sum(v for k, v in nl.items() if k.startswith("record_tie_")), 0)
    for prop, exp in (("creator", 1), ("contributor", 0)):
        row("stats_subject_only_changed", prop, "", nl.get(f"subject_only_changed_{prop}", 0), exp)
    for key in ("subject_only_dropped", "subject_only_kept"):
        row("stats_" + key, "agent_label", "", nl.get(key, 0), "")
    for prop in PROPS:
        total = sum(v for k, v in nl.items()
                    if k.startswith((f"record_match_{prop}_", f"match_{prop}_"))
                    or k in (f"record_tie_{prop}", f"tie_{prop}", f"miss_{prop}"))
        row("stats_values_in_scope", prop, "", total, scope.get(prop, 0))
    uris = new_stats.get("agent_uris") or {}
    row("stats_agent_uris", "rows / check_digit_keys", "", f"{uris.get('rows')} / {uris.get('check_digit_keys')}", "")

    mocho_new = (work / "new-mocho.nq").read_text(encoding="utf-8")
    uni = ("<https://gemea.ise.fiz-karlsruhe.de/mocho/2IZ7S7B4QLJS3G7UVWE5FZQD4SGKWT7O> "
           "<http://purl.org/dc/terms/contributor> <https://d-nb.info/gnd/35074-6> ")
    row("example_2IZ7S7B4_keeps_35074-6", "graph/mocho", "", int(uni in mocho_new), 1)
    my4 = "<https://gemea.ise.fiz-karlsruhe.de/mocho/MY4DAFKLDWILXLIWEEA2KRTNQJQWWBNP> "
    row("example_MY4DAFKL_literal", "graph/mocho", "",
        int(f'{my4}<http://purl.org/dc/elements/1.1/creator> "Neumann, Johann Georg"@zxx ' in mocho_new), 1)
    row("example_MY4DAFKL_no_4441165-0_link", "graph/mocho", "",
        int(any(l.startswith(my4) and "4441165-0" in l and "subject" not in l for l in mocho_new.splitlines())), 0)

    new_objects: dict[str, set[str]] = defaultdict(set)
    for line in mocho_new.splitlines():
        oid = line[len(CHO_BASE):len(CHO_BASE) + 32]
        if line.startswith(CHO_BASE) and oid in expected_records and line[len(CHO_BASE) + 32] == ">":
            new_objects[oid].add(_object(line))
    for r in sorted(changed, key=lambda r: (r["obj_id"], r["property"])):
        ok, desc = check_value(r, by_record.get(r["obj_id"], []), new_objects[r["obj_id"]])
        rows.append([f"value_{r['property']}", r["obj_id"], r["target_L"] or "literal", desc,
                     "L -> N of the simulation", "yes" if ok else "no"])
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("--sim-csv", "--base-dir", "--new-dir", "--out"):
        parser.add_argument(name, type=Path, required=True)
    parser.add_argument("--base-label", required=True)
    parser.add_argument("--new-label", required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    needed = [args.sim_csv] + [d / f"{STEM}{s}" for d in (args.base_dir, args.new_dir)
                               for s in (".nq", "-stats.json", "-werk-staging.duckdb")]
    for path in needed:
        if not path.is_file():
            print(f"ERROR: {path} not found", file=sys.stderr)
            return 1
    if args.out.exists() and not args.force:
        print(f"ERROR: {args.out} exists; pass --force to overwrite", file=sys.stderr)
        return 1
    if not args.out.parent.is_dir():
        print(f"ERROR: output folder {args.out.parent} does not exist", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        rows = build(args, Path(tmp))
    tmp_out = args.out.with_suffix(args.out.suffix + ".tmp")
    with open(tmp_out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["measure", "scope", args.base_label, args.new_label, "expected", "match"])
        writer.writerows(rows)
    tmp_out.replace(args.out)
    bad = [r for r in rows if r[5] == "no"]
    for r in bad:
        print(f"MISMATCH {r}", file=sys.stderr)
    print(f"wrote {len(rows)} rows to {args.out}; {len(bad)} mismatches")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
