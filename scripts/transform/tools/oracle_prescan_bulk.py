"""oracle_prescan_bulk: oracle and timing for sprint-01 draft 39 amendment 1 `prescan bulk inserts` (gemea #42).

Usage:   python -m transform.tools.oracle_prescan_bulk compare --base-dir BASE --new-dir NEW --base-label 804de0b
             --new-label <commit> --out DIR/draft39a_oracle_<commit>_<date>.csv [--force]
         python -m transform.tools.oracle_prescan_bulk bench --workdir DIR --out DIR/draft39a_timing_<commit>_<date>.csv
             [--force]
         (run from scripts/)
Inputs:  compare: two prescan output folders, each with prov.duckdb, concepts.duckdb, agents.duckdb, gf.parquet,
         prov-shared.nq (from prescan regen), regen.log and time.txt (prescan_s=…, regen_s=…).
         bench: an empty scratch folder for the timing DBs (about 300 MB).
Outputs: compare: measure, scope, base, new, expected, match; exit 1 on a mismatch.
         bench: case, rows, preexisting_rows, seconds, rows_per_s, limit_s, within_limit; exit 1 when a case with a
         limit is over it. Exit 2 on a usage error.
Deps:    Python 3.9+, duckdb, pyarrow; transform.prescan (append_prov_facts, _write_labels_db).
Assumes: spec 39-20261216 §G.5. Tables are compared as sorted row sets plus their schema; the Parquet byte for
         byte; prov-shared.nq as sorted lines (regen output order is not stable); the regen log line with
         prov_source_multi_dataset / prov_dataset_multi_type is compared without its timestamp. The executemany
         cases of bench run the statements prescan.py used at 804de0b.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import sys
import time
from pathlib import Path
from typing import Any

TABLES = (("prov.duckdb", "prov_facts"), ("prov.duckdb", "prov_entities"),
          ("concepts.duckdb", "concept_labels"), ("agents.duckdb", "agent_labels"))
MULTI_RE = re.compile(r"prov_source_multi_dataset.*|prov_dataset_multi_type.*")


def table_state(db: Path, table: str) -> tuple[str, int, list[tuple[Any, ...]]]:
    """(hash of the sorted rows, row count, schema) of one table, read-only."""
    import duckdb
    conn = duckdb.connect(str(db), read_only=True)
    try:
        rows = sorted(conn.execute(f"SELECT * FROM {table}").fetchall(), key=repr)
        schema = conn.execute("SELECT column_name, data_type, is_nullable FROM information_schema.columns "
                              "WHERE table_name = ? ORDER BY ordinal_position", [table]).fetchall()
    finally:
        conn.close()
    digest = hashlib.sha256(repr(rows).encode("utf-8")).hexdigest()[:16]
    return digest, len(rows), schema


def file_sha(path: Path, sort_lines: bool = False) -> str:
    """SHA-256 (first 16 hex) of a file, or of its sorted lines."""
    data = path.read_bytes()
    if sort_lines:
        data = b"".join(sorted(data.splitlines(keepends=True)))
    return hashlib.sha256(data).hexdigest()[:16]


def multi_line(log: Path) -> str:
    """The regen log's multi-dataset / multi-type counts, without the timestamp."""
    hits = [m.group(0).strip() for line in log.read_text(encoding="utf-8").splitlines() for m in [MULTI_RE.search(line)]
            if m]
    return " | ".join(hits)


def timings(path: Path) -> dict[str, str]:
    return dict(part.split("=", 1) for part in path.read_text(encoding="utf-8").split())


def compare(base: Path, new: Path) -> list[list[Any]]:
    """The oracle rows for two prescan output folders."""
    rows: list[list[Any]] = []

    def row(measure: str, scope: str, b: Any, n: Any, exp: Any) -> None:
        rows.append([measure, scope, b, n, exp, "" if exp == "" else ("yes" if str(n) == str(exp) else "no")])

    for db, table in TABLES:
        bh, bn, bs = table_state(base / db, table)
        nh, nn, ns = table_state(new / db, table)
        row("rows", table, bn, nn, bn)
        row("sorted_rows_sha256", table, bh, nh, bh)
        row("schema_equal", table, "", int(bs == ns), 1)
    bp, np_ = file_sha(base / "gf.parquet"), file_sha(new / "gf.parquet")
    row("parquet_sha256", "gf.parquet", bp, np_, bp)
    bq, nq = file_sha(base / "prov-shared.nq", True), file_sha(new / "prov-shared.nq", True)
    row("regen_sorted_lines_sha256", "prov-shared.nq", bq, nq, bq)
    row("regen_lines", "prov-shared.nq", len((base / "prov-shared.nq").read_bytes().splitlines()),
        len((new / "prov-shared.nq").read_bytes().splitlines()), "")
    bm, nm = multi_line(base / "regen.log"), multi_line(new / "regen.log")
    row("regen_multi_log_line", "regen.log", bm, nm, bm)
    bt, nt = timings(base / "time.txt"), timings(new / "time.txt")
    for key in ("prescan_s", "regen_s"):
        row("wall_time", key, bt.get(key, ""), nt.get(key, ""), "")
    return rows


def _fill(conn: Any, table: str, n: int, label: bool) -> None:
    """n synthetic rows, written set-based (setup only, not timed)."""
    if label:
        conn.execute(f"INSERT INTO {table} SELECT 'urn:pre:' || i, 'label ' || i FROM range({n}) t(i)")
    else:
        conn.execute(f"INSERT INTO {table} SELECT 'urn:s:' || (i % 100000), 'kind', 'v' || i FROM range({n}) t(i)")


def bench(workdir: Path) -> list[list[Any]]:
    """Timing cases of §G.5: the new helpers on large tables, the old executemany statements for comparison."""
    import duckdb

    from transform.prescan import _PROV_FACTS_DDL, _write_labels_db, append_prov_facts
    out: list[list[Any]] = []
    label_ddl = "CREATE TABLE IF NOT EXISTS agent_labels (uri VARCHAR PRIMARY KEY, label VARCHAR)"

    def case(name: str, rows: int, pre: int, seconds: float, limit: float | None) -> None:
        out.append([name, rows, pre, f"{seconds:.2f}", int(rows / seconds) if seconds else "",
                    "" if limit is None else limit, "" if limit is None else ("yes" if seconds < limit else "no")])

    facts_db = workdir / "facts.duckdb"
    conn = duckdb.connect(str(facts_db))
    conn.execute(_PROV_FACTS_DDL)
    _fill(conn, "prov_facts", 5_000_000, label=False)
    conn.close()
    facts = [(f"urn:new:{i % 50000}", "dataset", f"value {i}") for i in range(500_000)]
    start = time.perf_counter()
    append_prov_facts(facts_db, facts)
    case("arrow_append_prov_facts", len(facts), 5_000_000, time.perf_counter() - start, 10.0)

    labels_db = workdir / "labels.duckdb"
    conn = duckdb.connect(str(labels_db))
    conn.execute(label_ddl)
    _fill(conn, "agent_labels", 2_000_000, label=True)
    conn.close()
    pending: dict[str, str | None] = {f"urn:pre:{i}" if i % 4 == 0 else f"urn:lab:{i}": None if i % 9 == 0
                                      else f"name {i}" for i in range(1_000_000)}
    start = time.perf_counter()
    _write_labels_db(labels_db, "agent_labels", pending)
    case("arrow_write_labels_db_or_ignore", len(pending), 2_000_000, time.perf_counter() - start, 10.0)

    old_db = workdir / "old.duckdb"
    conn = duckdb.connect(str(old_db))
    conn.execute(_PROV_FACTS_DDL)
    conn.execute(label_ddl)
    _fill(conn, "agent_labels", 2_000_000, label=True)
    start = time.perf_counter()
    conn.executemany("INSERT INTO prov_facts (subject_uri, kind, value) VALUES (?, ?, ?)", facts[:50_000])
    case("executemany_prov_facts_804de0b", 50_000, 0, time.perf_counter() - start, None)
    start = time.perf_counter()
    conn.executemany("INSERT OR IGNORE INTO agent_labels VALUES (?, ?)", list(pending.items())[:20_000])
    case("executemany_labels_or_ignore_804de0b", 20_000, 2_000_000, time.perf_counter() - start, None)
    conn.close()
    return out


def _write(path: Path, header: list[str], rows: list[list[Any]]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)
    tmp.replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    cmp_p = sub.add_parser("compare")
    for name in ("--base-dir", "--new-dir", "--out"):
        cmp_p.add_argument(name, type=Path, required=True)
    cmp_p.add_argument("--base-label", required=True)
    cmp_p.add_argument("--new-label", required=True)
    cmp_p.add_argument("--force", action="store_true")
    bench_p = sub.add_parser("bench")
    bench_p.add_argument("--workdir", type=Path, required=True)
    bench_p.add_argument("--out", type=Path, required=True)
    bench_p.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    if args.out.exists() and not args.force:
        print(f"ERROR: {args.out} exists; pass --force to overwrite", file=sys.stderr)
        return 1
    if not args.out.parent.is_dir():
        print(f"ERROR: output folder {args.out.parent} does not exist", file=sys.stderr)
        return 1
    if args.cmd == "compare":
        needed = [d / f for d in (args.base_dir, args.new_dir) for f in
                  ("prov.duckdb", "concepts.duckdb", "agents.duckdb", "gf.parquet", "prov-shared.nq", "regen.log",
                   "time.txt")]
        missing = [str(p) for p in needed if not p.is_file()]
        if missing:
            print(f"ERROR: not found: {', '.join(missing)}", file=sys.stderr)
            return 1
        rows = compare(args.base_dir, args.new_dir)
        _write(args.out, ["measure", "scope", args.base_label, args.new_label, "expected", "match"], rows)
        bad = [r for r in rows if r[5] == "no"]
    else:
        if not args.workdir.is_dir() or any(args.workdir.iterdir()):
            print(f"ERROR: --workdir {args.workdir} must be an existing empty folder", file=sys.stderr)
            return 1
        rows = bench(args.workdir)
        _write(args.out, ["case", "rows", "preexisting_rows", "seconds", "rows_per_s", "limit_s", "within_limit"],
               rows)
        bad = [r for r in rows if r[6] == "no"]
    for r in bad:
        print(f"MISMATCH {r}", file=sys.stderr)
    print(f"wrote {len(rows)} rows to {args.out}; {len(bad)} mismatches")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
