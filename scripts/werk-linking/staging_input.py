# Purpose:      Turn the transform's Werk staging table into the input of Werk linking step 1
#               (scripts/py/extract_werk_spans.py), with each record's contributors taken from the
#               analysis layer built from the same JSONL, and its sector,
#               hierarchy type and edm:hasType values, which route playbills (Theaterzettel) to a
#               performance link instead of mocho:manifests (werklink-D45), and its
#               dcterms:issued and dc:date values, passed on as delivered.
# Usage:        staging_input.py --staging <werk-staging.duckdb> --analysis-root <data/analysis_goethe_faust>
#                   --output <input.parquet> [--counts <counts.csv>] [--dry-run] [--force]
# Inputs:       --staging: DuckDB file with table werk_staging (ddb_obj_id, dc_title, type_group,
#                   creator_uris, creator_literals; sector, htype, has_type_label, dc_issued, dc_date
#                   when the transform stages them), opened read-only.
#               --analysis-root: the analysis layer (scripts/analysis/extract_statements.py), its
#                   statements/**/*.parquet rows with class ProvidedCHO and property contributor, and,
#                   for a staging table without sector/htype/has_type_label, objects/**/*.parquet (sector,
#                   hierarchy_type) and the ProvidedCHO hasType rows.
# Outputs:      --output: Parquet with extract_werk_spans.py's COLUMNS plus type_group, sector,
#                   has_type, dc_issued and dc_date (hierarchy_type holds the htype code), one row per
#                   staged record, ordered by obj_id; <output>.json beside it: both inputs, the staging
#                   file's SHA-256, the counts, where the types and dates came from. --counts: the counts as CSV (default <output stem>_counts.csv).
#               Exit 0 ok, 1 failure, 2 usage error. --dry-run prints the counts and writes nothing.
# Dependencies: duckdb, pyarrow (requirements.txt).
# Assumptions:  dc_issued and dc_date have no analysis-layer fallback (the layer does not keep delivery
#               order): a staging table without them gives empty lists, logged and recorded as "absent".
#               dc_date, not dc_created: dc_created holds only the first plain-string dc:date.
#               The analysis-layer fallback gives hasType values in label order, not delivery order;
#               the routing only asks whether a value is present. Both inputs come from the same JSONL (the transform run's stats.json and the analysis
#               layer's _manifest name it); this is not checked. GND URIs are written as https
#               (tgdk-D26). Contributors are passed for every record; step 2 uses them only when a
#               record has no creator (werklink-D17, werk_link_rules.ddb_authors). Creator URIs come
#               without a name, so the author check falls back on names only for creator literals.

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NoReturn

import duckdb
import pyarrow as pa  # type: ignore[import-untyped]
import pyarrow.parquet as pq  # type: ignore[import-untyped]

GND_HTTP = "http://d-nb.info/gnd/"
GND_HTTPS = "https://d-nb.info/gnd/"
AUTHOR = pa.list_(pa.struct([("label", pa.string()), ("uri", pa.string())]))
SCHEMA = pa.schema(
    [
        ("obj_id", pa.string()),
        ("title", pa.string()),
        ("hierarchy_type", pa.string()),
        ("dc_type", pa.string()),
        ("lang", pa.string()),
        ("dc_creator", AUTHOR),
        ("dc_contributor", AUTHOR),
        ("type_group", pa.string()),
        ("sector", pa.int32()),
        ("has_type", pa.list_(pa.string())),
        ("dc_issued", pa.list_(pa.string())),
        ("dc_date", pa.list_(pa.string())),
    ]
)
# Staged by the v2.0 transform since its werk_staging change (2026-12-15); older tables lack them.
# has_type_label, not has_type: has_type holds hasType as delivered, mostly Concept references (IRIs);
# has_type_label holds their prefLabels ("Text", "Theaterzettel"), which the routing needs.
TYPE_COLUMNS = ["sector", "htype", "has_type_label"]
# Staged by the v2.0 release build (SPRINT GEMEA, 2026-12-16): every dcterms:issued and dc:date value of
# the ProvidedCHO as delivered (literal text, delivery order, empty values dropped). Read by name.
DATE_COLUMNS = ["dc_issued", "dc_date"]
COUNT_FIELDS = [
    "records",
    "with_creator",
    "without_creator",
    "without_creator_with_contributor",
    "without_creator_with_gnd_contributor",
    "with_contributor",
]

logger = logging.getLogger("staging_input")


def die(message: str) -> NoReturn:
    logger.error(message)
    sys.exit(1)


def https_gnd(uri: str) -> str:
    """A GND URI in https form (tgdk-D26); any other URI unchanged."""
    return GND_HTTPS + uri[len(GND_HTTP) :] if uri.startswith(GND_HTTP) else uri


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


# --- Input ---


def read_staging(path: Path) -> tuple[list[dict[str, Any]], bool, list[str]]:
    """The staged records, ordered by ddb_obj_id (16,026 rows for Goethe-Faust: small enough to hold), whether
    the table has the sector, htype and has_type_label columns (read as has_type), and which of
    DATE_COLUMNS it has."""
    conn = duckdb.connect(str(path), read_only=True)
    try:
        present = {row[0] for row in conn.execute("DESCRIBE werk_staging").fetchall()}
        staged_types = all(c in present for c in TYPE_COLUMNS)
        columns = ["ddb_obj_id", "dc_title", "type_group", "creator_uris", "creator_literals"]
        columns += ["sector", "htype", "has_type_label AS has_type"] if staged_types else []
        staged_dates = [c for c in DATE_COLUMNS if c in present]
        columns += staged_dates
        cursor = conn.execute(f"SELECT {', '.join(columns)} FROM werk_staging ORDER BY ddb_obj_id")
        names = [d[0] for d in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()], staged_types, staged_dates
    finally:
        conn.close()


def read_contributors(root: Path, obj_ids: list[str]) -> dict[str, list[dict[str, str]]]:
    """Each record's ProvidedCHO contributors as {label, uri}, in the layer's order, duplicates dropped."""
    conn = duckdb.connect()
    try:
        conn.register("ids", pa.table({"obj_id": pa.array(obj_ids, pa.string())}))
        pattern = str(root / "statements" / "**" / "*.parquet")
        rows = conn.execute(
            "SELECT s.obj_id, s.label, s.target_uri FROM read_parquet(?, hive_partitioning = true) s "
            "JOIN ids USING (obj_id) WHERE s.class = 'ProvidedCHO' AND s.property = 'contributor' "
            "ORDER BY s.obj_id, s.label, s.target_uri",
            [pattern],
        ).fetchall()
    finally:
        conn.close()
    result: dict[str, list[dict[str, str]]] = {}
    for obj_id, label, uri in rows:
        entry = {"label": label or "", "uri": https_gnd(uri or "")}
        if (entry["label"] or entry["uri"]) and entry not in result.setdefault(obj_id, []):
            result[obj_id].append(entry)
    return result


def read_types(root: Path, obj_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Each record's sector, htype and hasType values from the analysis layer, for a staging table without them."""
    conn = duckdb.connect()
    try:
        conn.register("ids", pa.table({"obj_id": pa.array(obj_ids, pa.string())}))
        objects = conn.execute(
            "SELECT o.obj_id, o.sector, o.hierarchy_type FROM read_parquet(?, hive_partitioning = true) o "
            "JOIN ids USING (obj_id)",
            [str(root / "objects" / "**" / "*.parquet")],
        ).fetchall()
        has_types = conn.execute(
            "SELECT s.obj_id, list(DISTINCT s.label ORDER BY s.label) FROM read_parquet(?, hive_partitioning = true) s "
            "JOIN ids USING (obj_id) WHERE s.class = 'ProvidedCHO' AND s.property = 'hasType' AND s.label IS NOT NULL "
            "GROUP BY s.obj_id",
            [str(root / "statements" / "**" / "*.parquet")],
        ).fetchall()
    finally:
        conn.close()
    values = dict(has_types)
    return {obj_id: {"sector": sector, "htype": htype, "has_type": values.get(obj_id, [])} for obj_id, sector, htype in objects}


# --- Conversion ---


def step1_row(staged: dict[str, Any], contributors: list[dict[str, str]]) -> dict[str, Any]:
    """One record in the form extract_werk_spans.py reads (its COLUMNS plus type_group, sector, has_type,
    dc_issued, dc_date)."""
    creators = [{"label": "", "uri": https_gnd(uri)} for uri in staged.get("creator_uris") or [] if uri]
    creators += [{"label": name, "uri": ""} for name in staged.get("creator_literals") or [] if name]
    return {
        "obj_id": staged["ddb_obj_id"],
        "title": staged.get("dc_title") or "",
        "hierarchy_type": staged.get("htype") or "",
        "dc_type": "",
        "lang": "",
        "dc_creator": creators,
        "dc_contributor": contributors,
        "type_group": staged.get("type_group") or "",
        "sector": staged.get("sector"),
        "has_type": [value for value in staged.get("has_type") or [] if value],
        "dc_issued": [value for value in staged.get("dc_issued") or [] if value],
        "dc_date": [value for value in staged.get("dc_date") or [] if value],
    }


def count_rows(rows: list[dict[str, Any]]) -> dict[str, int]:
    """How many records have creators, and how many of those without one gain a contributor."""
    counts = dict.fromkeys(COUNT_FIELDS, 0)
    for row in rows:
        has_creator = bool(row["dc_creator"])
        contributors = row["dc_contributor"]
        counts["records"] += 1
        counts["with_creator" if has_creator else "without_creator"] += 1
        counts["with_contributor"] += bool(contributors)
        if not has_creator and contributors:
            counts["without_creator_with_contributor"] += 1
            counts["without_creator_with_gnd_contributor"] += any(c["uri"].startswith(GND_HTTPS) for c in contributors)
    return counts


# --- Output ---


def write_parquet(rows: list[dict[str, Any]], path: Path) -> None:
    """Write via a temporary file in the same folder, so a stopped run leaves no half file."""
    temp = path.with_name(path.name + ".tmp")
    try:
        pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), temp)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def write_counts(counts: dict[str, int], path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["measure", "records"])
        writer.writerows([name, counts[name]] for name in COUNT_FIELDS)


def write_record(
    args: argparse.Namespace, counts: dict[str, int], types_from: str, dates_from: dict[str, str], path: Path
) -> None:
    manifest = args.analysis_root / "_manifest"
    record = {
        "staging": {"path": str(args.staging), "sha256": sha256(args.staging)},
        "analysis_root": {"path": str(args.analysis_root), "manifest": sorted(p.name for p in manifest.glob("*"))},
        "output": {"path": str(args.output), "sha256": sha256(args.output)},
        "counts": counts,
        "types_from": types_from,
        "dates_from": dates_from,
        "written_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),  # noqa: UP017 (3.9-compatible)
    }
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# --- Main ---


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__ or "staging_input")
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--analysis-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--counts", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="print the counts, write nothing")
    parser.add_argument("--force", action="store_true", help="overwrite existing output")
    args = parser.parse_args(argv)
    if args.output.suffix != ".parquet":
        parser.error("--output must end in .parquet")
    args.counts = args.counts or args.output.with_name(args.output.stem + "_counts.csv")
    return args


def preflight(args: argparse.Namespace) -> None:
    if not args.staging.is_file():
        die(f"{args.staging}: no such file (the transform run's *-werk-staging.duckdb)")
    for part in ("statements", "objects"):
        if not (args.analysis_root / part).is_dir():
            die(f"{args.analysis_root}/{part}: missing (build it with scripts/analysis/extract_statements.py)")
    if args.dry_run:
        return
    if not args.output.parent.is_dir():
        die(f"{args.output.parent}: no such folder")
    taken = [p for p in (args.output, args.counts, args.output.with_suffix(".json")) if p.exists()]
    if taken and not args.force:
        die(f"{', '.join(map(str, taken))} exist; use --force to overwrite")


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = parse_args(argv)
    preflight(args)
    staged, staged_types, staged_dates = read_staging(args.staging)
    obj_ids = [s["ddb_obj_id"] for s in staged]
    contributors = read_contributors(args.analysis_root, obj_ids)
    types_from = "werk_staging" if staged_types else "analysis_layer"
    if not staged_types:
        logger.info("werk_staging has no %s; taking them from the analysis layer", ", ".join(TYPE_COLUMNS))
        types = read_types(args.analysis_root, obj_ids)
        staged = [dict(s, **types.get(s["ddb_obj_id"], {})) for s in staged]
    dates_from = {c: "werk_staging" if c in staged_dates else "absent" for c in DATE_COLUMNS}
    missing = [c for c in DATE_COLUMNS if c not in staged_dates]
    if missing:
        logger.warning("werk_staging has no %s; writing empty lists (no analysis-layer fallback)", ", ".join(missing))
    rows = [step1_row(s, contributors.get(s["ddb_obj_id"], [])) for s in staged]
    counts = count_rows(rows)
    logger.info("Counts: %s", counts)
    if args.dry_run:
        return 0
    write_parquet(rows, args.output)
    write_counts(counts, args.counts)
    write_record(args, counts, types_from, dates_from, args.output.with_suffix(".json"))
    logger.info("Wrote %d rows -> %s", len(rows), args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
