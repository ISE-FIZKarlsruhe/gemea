"""build_agent_link_table: build the agent name -> URI link table (DuckDB) from the DDB analysis Parquet.

Usage:   build_agent_link_table.py --root DIR --out FILE.duckdb [--sectors 1 2 ...] [--memory-limit 4GB]
                                   [--threads N] [--temp-dir DIR] [--force] [--dry-run]
Inputs:  <root>/statements/sector=<N>/class=Agent/*.parquet, written by extract_statements.py
         (columns used: obj_id, sector, class, node_uri, property, label). Only Agent prefLabel rows are read.
Outputs: FILE.duckdb with five tables (written to FILE.duckdb.tmp, renamed when every check passes):
           agent_label_uri  one row per (label, normalised URI): delivered URI form, values, records, sectors
           link_tiers       one row per label: tier T1 (exactly one normalised URI) or T4 (more than one)
           link_table       the T1 labels only: label, uri (most frequent delivered form), uri_norm, uri_form
                            (gnd_number, gnd_hyphen, ddb_org), records, sectors
           rejected_uris    Agent URIs kept out of the table, per reason (whitespace, two_schemes, bare_prefix,
                            gnd_id_malformed, not_gnd_or_ddb_org), with counts and one example
           build_info       key/value: build time, root, sectors, input files and bytes, row counts, script SHA-256
         Exit 0 = built and checked, 1 = input, output or check failure, 2 = usage error.
Deps:    Python >= 3.9, duckdb >= 1.1 (tested with 1.4.4).
Assumes: props-mapping Decision 20 (sprint-01 draft 14, gemea #18): the label is the Agent node's own
         skos:prefLabel, trimmed, compared exactly (no case folding, no comma order: that is T2, not built);
         a link target is a GND IRI with an ID or a DDB organisation IRI (props-mapping Decision 7), with no
         whitespace and one scheme; a bare authority prefix (http(s)://d-nb.info/gnd/ with no ID) and pseudo-URIs
         such as http://deutsche-digitale-bibliothek.de/edm/event/.../agent/-1 are rejected; URIs are normalised
         for counting only (https -> http, no trailing /). Record-local IDs (32-character abouts) are never link targets.
         One DuckDB query of about a minute on the full corpus; an interrupted run leaves no output (the
         .tmp file is removed) and is rerun from the start.
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import os
import resource
import shutil
import sys
import time
from pathlib import Path

import duckdb

# ── Config ──────────────────────────────────────────────────────────────────────
ALL_SECTORS = [1, 2, 3, 4, 5, 6, 7]
DEFAULT_MEMORY_LIMIT = "4GB"
DEFAULT_THREADS = max(1, min(4, (os.cpu_count() or 2) // 2))

# A link target is a GND or DDB organisation IRI (props-mapping Decision 7), and nothing else.
RE_WHITESPACE = r"\s"
RE_TWO_SCHEMES = r"^https?://.*https?://"           # concatenated or doubled prefix (CORTEX-05)
RE_BARE_PREFIX = r"^https?://d-nb\.info/gnd/?$"      # CORTEX-07
RE_GND_ANY = r"^https?://d-nb\.info/gnd/"
RE_GND_ID = r"^https?://d-nb\.info/gnd/[0-9]+[0-9Xx]?(-[0-9Xx])?/?$"
RE_DDB_ORG = r"^https?://www\.deutsche-digitale-bibliothek\.de/organization/[A-Z2-7]{32}/?$"

# First matching reason wins; NULL = valid link target.
REJECT_REASON_SQL = f"""CASE
    WHEN regexp_matches(node_uri, '{RE_WHITESPACE}') THEN 'whitespace'
    WHEN regexp_matches(node_uri, '{RE_TWO_SCHEMES}') THEN 'two_schemes'
    WHEN regexp_matches(node_uri, '{RE_BARE_PREFIX}') THEN 'bare_prefix'
    WHEN regexp_matches(node_uri, '{RE_GND_ID}') THEN NULL
    WHEN regexp_matches(node_uri, '{RE_GND_ANY}') THEN 'gnd_id_malformed'
    WHEN regexp_matches(node_uri, '{RE_DDB_ORG}') THEN NULL
    ELSE 'not_gnd_or_ddb_org' END"""

# The form of a valid target, so the precision sample can be split by it.
URI_FORM_SQL = f"""CASE
    WHEN regexp_matches(uri, '^https?://d-nb\\.info/gnd/[0-9]+[0-9Xx]?/?$') THEN 'gnd_number'
    WHEN regexp_matches(uri, '{RE_GND_ID}') THEN 'gnd_hyphen'
    ELSE 'ddb_org' END"""

log = logging.getLogger("build_agent_link_table")


# ── Helpers ─────────────────────────────────────────────────────────────────────
def die(message: str) -> None:
    """Log an error and exit 1."""
    log.error(message)
    sys.exit(1)


def agent_files(root: Path, sectors: list[int]) -> list[Path]:
    """The Agent Parquet files of the given sectors under root/statements."""
    files: list[Path] = []
    for sector in sectors:
        files.extend(sorted((root / "statements" / f"sector={sector}" / "class=Agent").glob("*.parquet")))
    return files


def file_sha256(path: Path) -> str:
    """SHA-256 of a file, read in 1 MB blocks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


# ── SQL ─────────────────────────────────────────────────────────────────────────
def sql_path_list(files: list[Path]) -> str:
    """A SQL list literal of file paths, single quotes escaped."""
    return "[" + ", ".join("'" + str(f).replace("'", "''") + "'" for f in files) + "]"


def build_sql(files_by_sector: dict[int, list[Path]]) -> list[str]:
    """The statements that fill the five tables, in order.

    The sector is taken from the folder (sector=N), not from the files, which do not store it.
    """
    per_sector = [
        f"SELECT obj_id, {int(sector)} AS sector, node_uri, trim(label) AS label "
        f"FROM read_parquet({sql_path_list(files)}, hive_partitioning = false, union_by_name = true) "
        f"WHERE class = 'Agent' AND property = 'prefLabel' "
        f"AND nullif(trim(label), '') IS NOT NULL AND node_uri LIKE 'http%'"
        for sector, files in sorted(files_by_sector.items())
    ]
    return [
        "CREATE TEMP TABLE agent_rows_raw AS\n" + "\nUNION ALL\n".join(per_sector),
        f"CREATE TEMP TABLE agent_rows AS SELECT *, {REJECT_REASON_SQL} AS reject_reason FROM agent_rows_raw",
        "DROP TABLE agent_rows_raw",
        """
        CREATE TABLE rejected_uris AS
        SELECT reject_reason AS reason,
               count(*) AS n_values, count(DISTINCT obj_id) AS n_records,
               min(node_uri) AS example_uri, min(label) AS example_label
        FROM agent_rows
        WHERE reject_reason IS NOT NULL
        GROUP BY reason ORDER BY reason
        """,
        """
        CREATE TABLE agent_label_uri AS
        WITH valid AS (
            SELECT obj_id, sector, node_uri, label,
                   regexp_replace(regexp_replace(node_uri, '^https://', 'http://'), '/$', '') AS uri_norm
            FROM agent_rows
            WHERE reject_reason IS NULL
        ),
        per_form AS (
            SELECT label, uri_norm, node_uri, count(*) AS n_form FROM valid GROUP BY ALL
        ),
        best_form AS (  -- most frequent delivered form; ties go to the alphabetically first
            SELECT label, uri_norm, node_uri AS uri
            FROM (SELECT *, row_number() OVER (PARTITION BY label, uri_norm ORDER BY n_form DESC, node_uri) AS rank
                  FROM per_form)
            WHERE rank = 1
        )
        SELECT v.label, v.uri_norm, b.uri,
               count(*) AS n_values, count(DISTINCT v.obj_id) AS n_records,
               list_sort(list(DISTINCT v.sector)) AS sectors
        FROM valid v JOIN best_form b USING (label, uri_norm)
        GROUP BY v.label, v.uri_norm, b.uri
        ORDER BY v.label, v.uri_norm
        """,
        """
        CREATE TABLE link_tiers AS
        SELECT label, count(*) AS n_uris, CASE WHEN count(*) = 1 THEN 'T1' ELSE 'T4' END AS tier,
               sum(n_records) AS n_records
        FROM agent_label_uri GROUP BY label ORDER BY label
        """,
        f"""
        CREATE TABLE link_table AS
        SELECT a.label, a.uri, a.uri_norm, {URI_FORM_SQL.replace("uri,", "a.uri,")} AS uri_form,
               a.n_records, a.sectors
        FROM agent_label_uri a JOIN link_tiers t USING (label)
        WHERE t.tier = 'T1' ORDER BY a.label
        """,
        "DROP TABLE agent_rows",
    ]


# ── Checks ──────────────────────────────────────────────────────────────────────
def check_link_table(conn: duckdb.DuckDBPyConnection) -> list[str]:
    """The Decision 20 guards on the built table; returns one message per failed check."""
    checks = {
        "URI with whitespace": f"SELECT count(*) FROM link_table WHERE regexp_matches(uri, '{RE_WHITESPACE}')",
        "URI with two schemes": f"SELECT count(*) FROM link_table WHERE regexp_matches(uri, '{RE_TWO_SCHEMES}')",
        "bare authority prefix": f"SELECT count(*) FROM link_table WHERE regexp_matches(uri, '{RE_BARE_PREFIX}')",
        "not a GND or DDB organisation IRI":
            f"SELECT count(*) FROM link_table WHERE NOT (regexp_matches(uri, '{RE_GND_ID}') "
            f"OR regexp_matches(uri, '{RE_DDB_ORG}'))",
        "label not unique": "SELECT count(*) - count(DISTINCT label) FROM link_table",
        "T4 label in link_table": "SELECT count(*) FROM link_table JOIN link_tiers USING (label) WHERE tier = 'T4'",
        "empty label": "SELECT count(*) FROM link_table WHERE label = ''",
    }
    failures = []
    for name, query in checks.items():
        bad = conn.execute(query).fetchone()[0]
        if bad:
            failures.append(f"{name}: {bad} rows")
    return failures


def write_build_info(conn: duckdb.DuckDBPyConnection, info: dict[str, str]) -> None:
    """Store the build facts and row counts as key/value rows."""
    for table in ("agent_label_uri", "link_tiers", "link_table", "rejected_uris"):
        info[f"rows_{table}"] = str(conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0])
    for tier in ("T1", "T4"):
        n = conn.execute("SELECT count(*) FROM link_tiers WHERE tier = ?", [tier]).fetchone()[0]
        info[f"labels_{tier}"] = str(n)
    conn.execute("CREATE TABLE build_info (key VARCHAR, value VARCHAR)")
    conn.executemany("INSERT INTO build_info VALUES (?, ?)", sorted(info.items()))


# ── Steps ───────────────────────────────────────────────────────────────────────
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Command-line options."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--root", type=Path, required=True, help="analysis root (extract_statements --out)")
    parser.add_argument("--out", type=Path, required=True, help="DuckDB file to write")
    parser.add_argument("--sectors", type=int, nargs="+", default=ALL_SECTORS, choices=ALL_SECTORS)
    parser.add_argument("--memory-limit", default=DEFAULT_MEMORY_LIMIT, help="DuckDB memory limit (default 4GB)")
    parser.add_argument("--threads", type=int, default=DEFAULT_THREADS, help="DuckDB threads (default: half the cores, at most 4)")
    parser.add_argument("--temp-dir", type=Path, default=None, help="DuckDB spill folder (default: <out>.spill)")
    parser.add_argument("--force", action="store_true", help="overwrite an existing --out")
    parser.add_argument("--dry-run", action="store_true", help="check inputs and output, write nothing")
    return parser.parse_args(argv)


def preflight(args: argparse.Namespace) -> list[Path]:
    """Check input files, output target and disk; return the Agent Parquet files."""
    if not (args.root / "statements").is_dir():
        die(f"{args.root}/statements not found (is --root the extract_statements --out folder?)")
    files = agent_files(args.root, args.sectors)
    missing = [s for s in args.sectors if not agent_files(args.root, [s])]
    if missing:
        die(f"no Agent Parquet for sectors {missing} under {args.root}/statements (copy or extract them first)")
    if args.out.exists() and not args.force:
        die(f"{args.out} exists; pass --force to overwrite it")
    out_dir = args.out.resolve().parent
    if not out_dir.is_dir() or not os.access(out_dir, os.W_OK):
        die(f"{out_dir} is not a writable folder")
    input_bytes = sum(f.stat().st_size for f in files)
    free_bytes = shutil.disk_usage(out_dir).free
    if free_bytes < 2 * input_bytes:
        die(f"only {free_bytes / 1e9:.1f} GB free in {out_dir}; need about {2 * input_bytes / 1e9:.1f} GB")
    log.info("input: %d Agent Parquet files, %.2f GB, sectors %s", len(files), input_bytes / 1e9, args.sectors)
    log.info("output: %s (free disk %.0f GB); memory limit %s, %d threads",
             args.out, free_bytes / 1e9, args.memory_limit, args.threads)
    return files


def build(args: argparse.Namespace, files: list[Path]) -> None:
    """Fill FILE.duckdb.tmp, check it, then rename it to FILE.duckdb."""
    tmp_path = args.out.with_name(args.out.name + ".tmp")
    spill_dir = args.temp_dir or args.out.with_name(args.out.name + ".spill")
    for stale in (tmp_path, tmp_path.with_name(tmp_path.name + ".wal")):
        stale.unlink(missing_ok=True)
    spill_dir.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    conn = duckdb.connect(str(tmp_path))
    try:
        conn.execute(f"SET memory_limit = '{args.memory_limit}'")
        conn.execute(f"SET threads = {int(args.threads)}")
        conn.execute("SET temp_directory = ?", [str(spill_dir)])
        conn.execute("SET preserve_insertion_order = false")
        files_by_sector = {sector: agent_files(args.root, [sector]) for sector in args.sectors}
        for statement in build_sql(files_by_sector):
            conn.execute(statement)
        failures = check_link_table(conn)
        if failures:
            die("link_table failed its checks, nothing written: " + "; ".join(failures))
        write_build_info(conn, {
            "built_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "root": str(args.root.resolve()),
            "sectors": " ".join(map(str, args.sectors)),
            "input_files": str(len(files)),
            "input_bytes": str(sum(f.stat().st_size for f in files)),
            "script_sha256": file_sha256(Path(__file__)),
            "duckdb_version": duckdb.__version__,
            "label_rule": "trim(Agent prefLabel), exact",
            "uri_rule": "GND IRI with an ID (digits, optional X, optional -check digit) or DDB organisation IRI; "
                        "no whitespace, one scheme; norm https->http, no trailing /",
        })
        conn.execute("CHECKPOINT")
        summary = dict(conn.execute("SELECT key, value FROM build_info").fetchall())
    except BaseException:
        conn.close()
        tmp_path.unlink(missing_ok=True)
        raise
    conn.close()
    if args.out.exists():
        args.out.unlink()
    tmp_path.rename(args.out)
    shutil.rmtree(spill_dir, ignore_errors=True)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    peak_mb = peak / 1e6 if sys.platform == "darwin" else peak / 1e3
    log.info("done in %.0f s, peak memory %.0f MB: %s labels T1, %s T4; link_table %s rows -> %s",
             time.monotonic() - started, peak_mb, summary["labels_T1"], summary["labels_T4"],
             summary["rows_link_table"], args.out)


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = parse_args(argv)
    files = preflight(args)
    if args.dry_run:
        log.info("dry run: nothing written")
        return 0
    try:
        build(args, files)
    except KeyboardInterrupt:
        log.error("interrupted; no output written, rerun the same command")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
