"""oracle_werk_staging_dates: oracle CSV for the werk_staging dc_date and dc_issued columns (Werk linking TD010).

Usage:   python -m transform.tools.oracle_werk_staging_dates --base-dir BASE_RUN --new-dir NEW_RUN
             [--stem items-all-goethe-faust] [--expect-rows 16026]
             --base-label a0db6f4 --new-label <commit> --out werk_staging_dates_oracle_<commit>_<date>.csv [--force]
         (run from scripts/)
Inputs:  two transform run folders, one at the branch base and one with the date columns, each with <stem>.nq,
         <stem>-stats.json and <stem>-werk-staging.duckdb.
Outputs: one CSV, columns measure, scope, <base-label>, <new-label>, expected, match; exit 0 when every row with an
         expectation matches, 1 when one does not or on an error, 2 on a usage error.
Deps:    Python 3.9+, duckdb.
Assumes: "all graphs byte-identical" is checked on the whole .nq file (SHA-256, streamed in 1 MiB blocks); the
         stats blocks records, triples and dispatch are compared as parsed JSON, without the values that name a
         config file of the checkout (PATH_KEYS: records.agent_roles.lookup). The werk_staging tables are read by
         DuckDB (both files attached read-only); the first 14 columns are compared row by row with EXCEPT ALL.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

BLOCK_SIZE = 1 << 20
HEX_DIGITS = 16
STATS_BLOCKS = ("records", "triples", "dispatch")
# stats values that name a file of the checkout the run came from, not a result: ignored in the comparison
PATH_KEYS = (("records", "agent_roles", "lookup"),)
OLD_COLUMNS = (
    "ddb_obj_id", "cho_uri", "target_class", "dc_title", "dc_alternative", "dc_created",
    "creator_uris", "creator_literals", "type_group", "gnd_classes", "sector", "htype",
    "has_type", "has_type_label",
)
DATE_COLUMNS = ("dc_date", "dc_issued")


def die(message: str, code: int = 1) -> None:
    """Print an error and exit."""
    print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(code)


def without_paths(stats: dict[str, Any]) -> dict[str, Any]:
    """A copy of the stats without the PATH_KEYS values."""
    copy: dict[str, Any] = json.loads(json.dumps(stats))
    for path in PATH_KEYS:
        node: Any = copy
        for key in path[:-1]:
            node = node.get(key) if isinstance(node, dict) else None
        if isinstance(node, dict):
            node.pop(path[-1], None)
    return copy


def file_digest(path: Path) -> tuple[int, str]:
    """Size in bytes and the first 16 hex digits of the SHA-256 of a file, streamed."""
    sha = hashlib.sha256()
    size = 0
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(BLOCK_SIZE), b""):
            sha.update(block)
            size += len(block)
    return size, sha.hexdigest()[:HEX_DIGITS]


def fetch_row(con: Any, sql: str) -> tuple[Any, ...]:
    """The single row of an aggregate query."""
    row = con.execute(sql).fetchone()
    if row is None:
        raise ValueError(f"no row from: {sql}")
    return tuple(row)


def column_counts(con: Any, table: str, column: str) -> dict[str, int]:
    """Rows with a non-empty list, rows with more than one value, the longest list and all values of one column."""
    non_empty, several, longest, values = fetch_row(
        con,
        f"SELECT count(*) FILTER (WHERE len({column}) > 0), count(*) FILTER (WHERE len({column}) > 1), "
        f"coalesce(max(len({column})), 0), coalesce(sum(len({column})), 0) FROM {table}",
    )
    return {"rows_non_empty": non_empty, "rows_more_than_one": several, "max_length": longest, "values": values}


def werk_measures(base_db: Path, new_db: Path) -> dict[str, Any]:
    """Row counts, the 14-column row differences in both directions, and the date column counts of the new table."""
    import duckdb
    con = duckdb.connect()
    con.execute(f"ATTACH '{base_db}' AS base (READ_ONLY)")
    con.execute(f"ATTACH '{new_db}' AS new (READ_ONLY)")
    cols = ", ".join(OLD_COLUMNS)
    measures: dict[str, Any] = {
        "rows_base": fetch_row(con, "SELECT count(*) FROM base.werk_staging")[0],
        "rows_new": fetch_row(con, "SELECT count(*) FROM new.werk_staging")[0],
        "only_base": fetch_row(con, f"SELECT count(*) FROM (SELECT {cols} FROM base.werk_staging EXCEPT ALL "
                                 f"SELECT {cols} FROM new.werk_staging)")[0],
        "only_new": fetch_row(con, f"SELECT count(*) FROM (SELECT {cols} FROM new.werk_staging EXCEPT ALL "
                                f"SELECT {cols} FROM base.werk_staging)")[0],
        "columns_new": [r[0] for r in con.execute("DESCRIBE new.werk_staging").fetchall()],
        "created_not_first_date": fetch_row(
            con, "SELECT count(*) FROM new.werk_staging WHERE dc_created <> '' "
                 "AND (len(dc_date) = 0 OR dc_date[1] <> dc_created)")[0],
    }
    for column in DATE_COLUMNS:
        measures[column] = column_counts(con, "new.werk_staging", column)
    con.close()
    return measures


def oracle_rows(base_nq: tuple[int, str], new_nq: tuple[int, str], base_stats: dict[str, Any],
                new_stats: dict[str, Any], werk: dict[str, Any], expect_rows: int | None) -> list[dict[str, object]]:
    """The oracle rows; match is "yes"/"no" where an expectation exists, else ""."""
    rows: list[dict[str, object]] = []

    def add(measure: str, scope: str, base_value: object, new_value: object, want: object = "") -> None:
        match = "" if want == "" else ("yes" if new_value == want else "no")
        rows.append({"measure": measure, "scope": scope, "base": base_value, "new": new_value,
                     "expected": want, "match": match})

    add("nq_bytes", "whole .nq file; all graphs byte-identical", base_nq[0], new_nq[0], base_nq[0])
    add("nq_sha256_16", "whole .nq file", base_nq[1], new_nq[1], base_nq[1])
    base_cmp, new_cmp = without_paths(base_stats), without_paths(new_stats)
    for block in STATS_BLOCKS:
        same = "same" if base_cmp.get(block) == new_cmp.get(block) else "differs"
        add(f"stats.{block}", "run stats block, parsed JSON, config file paths ignored", "", same, "same")
    want_rows = expect_rows if expect_rows is not None else werk["rows_base"]
    add("werk_staging_rows", "rows; expected = spec count (or base)", werk["rows_base"], werk["rows_new"], want_rows)
    add("werk_staging_rows_only_base", "first 14 columns, base EXCEPT ALL new", "", werk["only_base"], 0)
    add("werk_staging_rows_only_new", "first 14 columns, new EXCEPT ALL base", "", werk["only_new"], 0)
    add("werk_staging_columns", "new table, in order", "", ";".join(werk["columns_new"]),
        ";".join(OLD_COLUMNS + DATE_COLUMNS))
    add("dc_created_not_first_dc_date", "rows with dc_created that is not dc_date[1]", "",
        werk["created_not_first_date"], 0)
    for column in DATE_COLUMNS:
        for key, value in werk[column].items():
            add(f"{column}.{key}", "new werk_staging", "", value)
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
    parser.add_argument("--base-dir", type=Path, required=True)
    parser.add_argument("--new-dir", type=Path, required=True)
    parser.add_argument("--stem", default="items-all-goethe-faust")
    parser.add_argument("--expect-rows", type=int, default=None, help="expected werk_staging rows (default: base)")
    parser.add_argument("--base-label", required=True)
    parser.add_argument("--new-label", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--force", action="store_true", help="overwrite --out if it exists")
    return parser.parse_args(argv)


def run_files(run_dir: Path, stem: str) -> tuple[Path, Path, Path]:
    """The .nq, stats and werk_staging files of one run folder."""
    return run_dir / f"{stem}.nq", run_dir / f"{stem}-stats.json", run_dir / f"{stem}-werk-staging.duckdb"


def preflight(args: argparse.Namespace) -> None:
    """duckdb importable, inputs exist, the output folder exists, the output is not overwritten unasked."""
    try:
        import duckdb  # noqa: F401
    except ImportError:
        die("duckdb not installed (use the gemea .venv)")
    for run_dir in (args.base_dir, args.new_dir):
        for path in run_files(run_dir, args.stem):
            if not path.is_file():
                die(f"{path} not found (check the run folder and --stem)")
    if not args.out.parent.is_dir():
        die(f"{args.out.parent} does not exist (create it or pick another --out)")
    if args.out.exists() and not args.force:
        die(f"{args.out} exists (pass --force to overwrite)")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    preflight(args)
    base_nq, base_stats_path, base_db = run_files(args.base_dir, args.stem)
    new_nq, new_stats_path, new_db = run_files(args.new_dir, args.stem)
    base_stats = json.loads(base_stats_path.read_text(encoding="utf-8"))
    new_stats = json.loads(new_stats_path.read_text(encoding="utf-8"))
    rows = oracle_rows(file_digest(base_nq), file_digest(new_nq), base_stats, new_stats,
                       werk_measures(base_db, new_db), args.expect_rows)
    write_csv(rows, args.out, args.base_label, args.new_label)
    failed = [f"{r['measure']} ({r['scope']})" for r in rows if r["match"] == "no"]
    for item in failed:
        print(f"MISMATCH: {item}", file=sys.stderr)
    print(f"{len(rows)} rows → {args.out}; {len(failed)} mismatches")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
