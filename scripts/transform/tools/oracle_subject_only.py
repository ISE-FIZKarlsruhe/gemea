"""oracle_subject_only: oracle CSVs for sprint-01 draft 34 amendment 1 `subject-only candidates` (gemea #37).

Usage:   python -m transform.tools.oracle_subject_only --jsonl RECORDS.json --base-dir BASE_RUN --new-dir NEW_RUN
             --base-label 05e4d11 --new-label <commit> --out-prefix DIR/draft34a --date YYYYMMDD [--force]
         (run from scripts/)
Inputs:  the JSONL the two runs read; two transform output folders (<stem>.nq, <stem>-stats.json,
         <stem>-werk-staging.duckdb), one at the branch base and one with the amendment.
Outputs: <prefix>_oracle_<new>_<date>.csv     measure, scope, base, new, expected, match
         <prefix>_records_<new>_<date>.csv    one row per record with a subject-only counter or a changed line
         <prefix>_lines_<new>_<date>.csv      every graph/mocho line removed or added, with its record
         exit 0 when every check matches, 1 on a mismatch or an error, 2 on a usage error.
Deps:    Python 3.9+, duckdb; the transform package (resolve_agent_values gives the per-record counters).
Assumes: spec 34-20261216 §E. The expected record set is the records whose resolve_agent_values counters show
         subject_only_changed_* > 0; the run output is checked against it independently: graph/ddbedm and
         graph/prov ordered hashes, a line diff of graph/mocho (BSD/GNU diff) attributed to records by the
         CHO subject or, for agent-node lines, by the record whose link to that IRI changed, and a werk_staging
         row diff. The graph/mocho lines of both runs are written to temporary files for the diff.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from transform.agent_resolution import (
    AGENT_LABEL_KEYS,
    CONTRIBUTOR_EVENT_KEYS,
    resolve_agent_values,
)
from transform.utils import get_object_id

GRAPH_BASE = "https://gemea.ise.fiz-karlsruhe.de/graph/"
G_DDBEDM, G_MOCHO, G_PROV = (f"<{GRAPH_BASE}{g}>" for g in ("ddbedm", "mocho", "prov"))
CHO_RE = re.compile(r"^<https://gemea\.ise\.fiz-karlsruhe\.de/mocho/([A-Z0-9]{32})[>/#]")
COUNTER_KEYS = ("subject_only_dropped", "subject_only_changed_creator", "subject_only_changed_contributor")
STEM = "items-all-goethe-faust"
HEX = 16


def record_counters(jsonl: Path) -> dict[str, Counter[str]]:
    """Per record, the amendment's counters from resolve_agent_values (only records with a non-zero counter)."""
    out: dict[str, Counter[str]] = {}
    with open(jsonl, encoding="utf-8") as fh:
        for raw in fh:
            if not raw.strip():
                continue
            record = json.loads(raw)
            rdf = record["edm"]["RDF"]
            cho = rdf.get("ProvidedCHO") or {}
            if isinstance(cho, list):
                cho = cho[0] if cho else {}
            lctr: Counter[str] = Counter()
            resolve_agent_values(cho, rdf, None, Counter(), lctr)
            picked = Counter({k: lctr[k] for k in COUNTER_KEYS if lctr[k]})
            if picked:
                out[str(get_object_id(record))] = picked
    return out


def split_graphs(nq: Path, mocho_out: Path) -> tuple[dict[str, str], dict[str, int]]:
    """Ordered SHA-256 and line count per graph; graph/mocho lines copied to mocho_out."""
    hashes: dict[str, Any] = {}
    lines: Counter[str] = Counter()
    with open(nq, encoding="utf-8") as fh, open(mocho_out, "w", encoding="utf-8") as mo:
        for raw in fh:
            body = raw.rstrip("\n")
            if not body.endswith("> ."):
                continue
            graph = body[body.rindex(" <", 0, len(body) - 2) + 1:-2]
            lines[graph] += 1
            hashes.setdefault(graph, hashlib.sha256()).update(raw.encode("utf-8"))
            if graph == G_MOCHO:
                mo.write(raw)
    return {g: h.hexdigest()[:HEX] for g, h in hashes.items()}, dict(lines)


def mocho_diff(base: Path, new: Path) -> list[tuple[str, str]]:
    """(removed|added, line) for every differing graph/mocho line (diff of the two files)."""
    run = subprocess.run(["diff", str(base), str(new)], capture_output=True, text=True, check=False)
    if run.returncode not in (0, 1):
        raise RuntimeError(f"diff failed: {run.stderr.strip()}")
    out = []
    for line in run.stdout.splitlines():
        if line.startswith("< "):
            out.append(("removed", line[2:]))
        elif line.startswith("> "):
            out.append(("added", line[2:]))
    return out


def attribute(changes: list[tuple[str, str]]) -> tuple[dict[str, list[tuple[str, str]]], list[tuple[str, str]]]:
    """Changed lines per record: CHO-subject lines by their ID; agent-node lines by the record linking the IRI.

    Each record writes its own node lines for the IRIs it links, so the n-th removed (added) node line of an
    IRI belongs to the n-th record, in file order, whose link to that IRI was removed (added).
    """
    per: dict[str, list[tuple[str, str]]] = defaultdict(list)
    linked: dict[tuple[str, str], list[str]] = defaultdict(list)   # (kind, object IRI) → records, file order
    rest: list[tuple[str, str]] = []
    for kind, line in changes:
        m = CHO_RE.match(line)
        if m:
            per[m.group(1)].append((kind, line))
            obj = line.split(" ", 2)[2].rsplit(" ", 2)[0]
            owners = linked[(kind, obj)]
            if obj.startswith("<") and m.group(1) not in owners:
                owners.append(m.group(1))
        else:
            rest.append((kind, line))
    seen: Counter[tuple[str, str, str]] = Counter()
    unattributed = []
    for kind, line in rest:
        subject, pred = line.split(" ", 2)[:2]
        index = seen[(kind, subject, pred)]
        seen[(kind, subject, pred)] += 1
        owners = linked.get((kind, subject), [])
        if index < len(owners):
            per[owners[index]].append((kind, line))
        else:
            unattributed.append((kind, line))
    return per, unattributed


def werk_diff(base_db: Path, new_db: Path) -> set[str]:
    """IDs of werk_staging rows that differ between the two runs (either direction)."""
    import duckdb
    con = duckdb.connect()
    con.execute(f"ATTACH '{base_db}' AS b (READ_ONLY)")
    con.execute(f"ATTACH '{new_db}' AS n (READ_ONLY)")
    rows = con.execute("SELECT ddb_obj_id FROM ((SELECT * FROM b.werk_staging EXCEPT ALL SELECT * FROM n.werk_staging)"
                       " UNION ALL (SELECT * FROM n.werk_staging EXCEPT ALL SELECT * FROM b.werk_staging))").fetchall()
    con.close()
    return {r[0] for r in rows}


def _block(stats: dict[str, Any], key: str) -> dict[str, int]:
    return dict((stats.get("records") or {}).get(key) or {})


def stats_rows(base: dict[str, Any], new: dict[str, Any], per: dict[str, Counter[str]]) -> list[list[Any]]:
    """Counter checks of §E: totals equal the per-record sums; outcome totals kept; bounded moves."""
    rows: list[list[Any]] = []
    bl, nl = _block(base, "agent_label"), _block(new, "agent_label")
    for key in COUNTER_KEYS:
        rows.append(["stats_agent_label", key, bl.get(key, ""), nl.get(key, 0),
                     sum(c[key] for c in per.values())])
    for prop in ("creator", "contributor"):
        keys = [k for k in AGENT_LABEL_KEYS if k.endswith(f"_{prop}") or f"_{prop}_" in k]
        keys = [k for k in keys if not k.startswith("subject_only")]
        total = (sum(bl.get(k, 0) for k in keys), sum(nl.get(k, 0) for k in keys))
        rows.append(["stats_values_in_scope", prop, total[0], total[1], total[0]])
        changed = nl.get(f"subject_only_changed_{prop}", 0)
        moved = sum(abs(nl.get(k, 0) - bl.get(k, 0)) for k in keys)
        rows.append(["stats_outcome_moves_le_2x_changed", prop, 0, moved, f"<= {2 * changed}"])
        rows[-1].append("yes" if moved <= 2 * changed else "no")
        for k in keys:
            if bl.get(k, 0) != nl.get(k, 0):
                rows.append(["stats_agent_label_delta", k, bl.get(k, 0), nl.get(k, 0), ""])
    bc, nc = _block(base, "contributor_event"), _block(new, "contributor_event")
    drop = sum(bc.get(k, 0) - nc.get(k, 0) for k in CONTRIBUTOR_EVENT_KEYS if k.endswith("_matched"))
    limit = nl.get("subject_only_changed_contributor", 0)
    rows.append(["stats_contributor_event_matched_drop", "sum *_matched", 0, drop, f"0..{limit}",
                 "yes" if 0 <= drop <= limit else "no"])
    return rows


def build(args: argparse.Namespace, work: Path) -> tuple[list[list[Any]], list[list[Any]], list[list[Any]]]:
    """The three CSV bodies: oracle checks, per-record rows, changed lines."""
    per = record_counters(args.jsonl)
    b_hash, b_lines = split_graphs(args.base_dir / f"{STEM}.nq", work / "base-mocho.nq")
    n_hash, n_lines = split_graphs(args.new_dir / f"{STEM}.nq", work / "new-mocho.nq")
    changes = mocho_diff(work / "base-mocho.nq", work / "new-mocho.nq")
    by_record, unattributed = attribute(changes)
    werk = werk_diff(args.base_dir / f"{STEM}-werk-staging.duckdb", args.new_dir / f"{STEM}-werk-staging.duckdb")
    expected = {oid for oid, c in per.items()
                if c["subject_only_changed_creator"] or c["subject_only_changed_contributor"]}

    rows: list[list[Any]] = []
    for graph in (G_DDBEDM, G_PROV):
        rows.append(["sha256_ordered", graph, b_hash.get(graph, ""), n_hash.get(graph, ""), b_hash.get(graph, "")])
    rows.append(["lines", G_MOCHO, b_lines.get(G_MOCHO, 0), n_lines.get(G_MOCHO, 0), ""])
    rows.append(["mocho_lines_removed", "graph/mocho", 0, sum(1 for k, _ in changes if k == "removed"), ""])
    rows.append(["mocho_lines_added", "graph/mocho", 0, sum(1 for k, _ in changes if k == "added"), ""])
    rows.append(["mocho_lines_unattributed", "graph/mocho", 0, len(unattributed), 0])
    rows.append(["records_subject_only_changed", "resolve_agent_values", 0, len(expected), ""])
    rows.append(["records_changed_not_expected", "graph/mocho", 0, len(set(by_record) - expected), 0])
    rows.append(["records_expected_not_changed", "graph/mocho", 0, len(expected - set(by_record)), 0])
    rows.append(["records_werk_changed_not_expected", "werk_staging", 0, len(werk - expected), 0])
    rows.append(["records_werk_changed", "werk_staging", 0, len(werk), ""])
    with open(args.base_dir / f"{STEM}-stats.json", encoding="utf-8") as fh:
        base_stats = json.load(fh)
    with open(args.new_dir / f"{STEM}-stats.json", encoding="utf-8") as fh:
        new_stats = json.load(fh)
    for row in rows:
        row.append("" if row[4] == "" else ("yes" if str(row[3]) == str(row[4]) else "no"))
    for row in stats_rows(base_stats, new_stats, per):
        if len(row) == 5:
            row.append("" if row[4] == "" else ("yes" if str(row[3]) == str(row[4]) else "no"))
        rows.append(row)

    records = []
    for oid in sorted(set(per) | set(by_record) | werk):
        c = per.get(oid, Counter())
        lines = by_record.get(oid, [])
        records.append([oid, *(c[k] for k in COUNTER_KEYS), sum(1 for k, _ in lines if k == "removed"),
                        sum(1 for k, _ in lines if k == "added"), "yes" if oid in werk else "no",
                        "yes" if (oid in expected) == bool(lines) and (oid in werk) <= (oid in expected) else "no"])
    line_rows = [[oid, kind, line] for oid in sorted(by_record) for kind, line in by_record[oid]]
    line_rows += [["", kind, line] for kind, line in unattributed]
    return rows, records, line_rows


def _write(path: Path, header: list[str], body: list[list[Any]]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(body)
    tmp.replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("--jsonl", "--base-dir", "--new-dir", "--out-prefix"):
        parser.add_argument(name, type=Path, required=True)
    for name in ("--base-label", "--new-label", "--date"):
        parser.add_argument(name, required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    needed = [args.jsonl] + [d / f"{STEM}{s}" for d in (args.base_dir, args.new_dir)
                             for s in (".nq", "-stats.json", "-werk-staging.duckdb")]
    for path in needed:
        if not path.is_file():
            print(f"ERROR: {path} not found", file=sys.stderr)
            return 1
    outs = {kind: Path(f"{args.out_prefix}_{kind}_{args.new_label}_{args.date}.csv")
            for kind in ("oracle", "records", "lines")}
    if not outs["oracle"].parent.is_dir():
        print(f"ERROR: output folder {outs['oracle'].parent} does not exist", file=sys.stderr)
        return 1
    existing = [str(p) for p in outs.values() if p.exists()]
    if existing and not args.force:
        print(f"ERROR: {', '.join(existing)} exist; pass --force to overwrite", file=sys.stderr)
        return 1

    with tempfile.TemporaryDirectory() as tmp:
        rows, records, line_rows = build(args, Path(tmp))
    _write(outs["oracle"], ["measure", "scope", args.base_label, args.new_label, "expected", "match"], rows)
    _write(outs["records"], ["ddb_obj_id", *COUNTER_KEYS, "mocho_lines_removed", "mocho_lines_added",
                             "werk_changed", "consistent"], records)
    _write(outs["lines"], ["ddb_obj_id", "change", "line"], line_rows)
    bad = [r for r in rows if r[5] == "no"] + [r for r in records if r[-1] == "no"]
    for r in bad:
        print(f"MISMATCH {r}", file=sys.stderr)
    print(f"wrote {outs['oracle']} ({len(rows)} rows), {len(records)} records, {len(line_rows)} lines; "
          f"{len(bad)} mismatches")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
