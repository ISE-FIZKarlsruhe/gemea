#!/usr/bin/env python3
"""
Purpose:  Profile the PROV-O lines the transform writes, as a single-process run does: per part and
          predicate (draft 39 §B.9 parts: cho, shared, source_record, binaries, edm_set, graph_level), with
          exact duplicate lines within a record and the number of distinct lines across all records.
          Runs today's emit_prov_triples, so the numbers follow the checked-out code.
Usage:    .venv/bin/python scripts/py/prov_line_profile.py <records.jsonl> [--limit N] [--out CSV]
                [--schema-tokens CSV]
Inputs:   JSONL of DDB records (one JSON object per line), e.g. the Goethe-Faust items-all file;
          data/reference/ddb-source-schema-tokens.csv (or --schema-tokens).
Outputs:  CSV (default data/processed/analysis/prov_line_profile_<YYYYMMDD>.csv) with columns
          kind,key,lines,distinct_lines,per_record; kind = summary | part | part_predicate;
          key = part or part:predicate. distinct_lines counts each line once over the whole run.
          Exit 1: missing input, no readable record, or a source type not in the token table.
Deps:     the transform package (scripts/transform); standard library only otherwise.
Assumes:  Shared nodes and facts are deduplicated across the run in one emitted dict, as in a single-process
          transform. Lines are kept as 8-byte hashes for the distinct count: about 16 bytes per distinct line
          plus set overhead, fine for Goethe-Faust (about 1.4 M lines), not meant for a full sector.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import itertools
import json
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))

from transform.constants import (
    DCTERMS_CONFORMS_TO,
    DCTERMS_IS_PART_OF,
    DDB_API_BASE,
    DDB_BASE,
    DEFAULT_SCHEMA_TOKENS,
    GRAPH_DDBEDM,
    GRAPH_MOCHO,
    GRAPH_PROV,
    RDF_TYPE,
)
from transform.emitters import emit_prov_triples
from transform.loaders import load_schema_tokens
from transform.utils import UnknownSourceTypeError

CHO_BASE = "urn:profile:cho:"
SOURCE_RECORD_PREDICATES = {f"<{RDF_TYPE}>", f"<{DCTERMS_IS_PART_OF}>", f"<{DCTERMS_CONFORMS_TO}>"}
GRAPH_LEVEL_SUBJECTS = {f"<{GRAPH_DDBEDM}>", f"<{GRAPH_MOCHO}>"}


def short_name(predicate: str) -> str:
    """Local name of a predicate IRI written as <...>."""
    return predicate.strip("<>").rsplit("/", 1)[-1].rsplit("#", 1)[-1]


def part_of(subject: str, predicate: str) -> str:
    """Which part of the prov output a line belongs to, by subject and predicate (draft 39 §B.9)."""
    if subject.startswith(f"<{CHO_BASE}"):
        return "cho"
    if subject in GRAPH_LEVEL_SUBJECTS:
        return "graph_level"
    if subject.startswith("<urn:ddbedm:edm-set:"):
        return "edm_set"
    if subject.startswith("<urn:ddbedm:") or subject == f"<{DDB_BASE}>":
        return "shared"
    if subject.startswith(f"<{DDB_API_BASE}"):
        return "source_record" if predicate in SOURCE_RECORD_PREDICATES else "binaries"
    return "other"


Emitter = Callable[[dict[str, Any], str, str, dict[str, str]], list[str]]


def profile(path: Path, limit: int | None, emit: Emitter) -> tuple[int, int, int, Counter[str], Counter[str]]:
    """Return records, within-record duplicates, and per key (part, part:predicate) lines and distinct lines."""
    emitted: dict[str, str] = {}
    lines_by_key: Counter[str] = Counter()
    distinct_by_key: Counter[str] = Counter()
    seen: set[bytes] = set()
    records = duplicates = total = 0
    with path.open(encoding="utf-8") as handle:
        for raw in itertools.islice(handle, limit):
            try:
                record = json.loads(raw)
            except json.JSONDecodeError:
                continue
            records += 1
            lines = emit(record, f"{CHO_BASE}{records}", GRAPH_PROV, emitted)
            total += len(lines)
            duplicates += len(lines) - len(set(lines))
            for line in lines:
                subject, predicate = line.split(" ", 2)[:2]
                part = part_of(subject, predicate)
                keys = (part, f"{part}:{short_name(predicate)}")
                for key in keys:
                    lines_by_key[key] += 1
                digest = hashlib.blake2b(line.encode("utf-8"), digest_size=8).digest()
                if digest not in seen:
                    seen.add(digest)
                    for key in keys:
                        distinct_by_key[key] += 1
    lines_by_key["__total__"] = total
    distinct_by_key["__total__"] = len(seen)
    return records, duplicates, total, lines_by_key, distinct_by_key


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("records", type=Path)
    parser.add_argument("--limit", type=int, default=None, help="first N lines only")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--schema-tokens", type=Path, default=DEFAULT_SCHEMA_TOKENS, dest="schema_tokens")
    args = parser.parse_args(argv)
    if not args.records.is_file():
        sys.exit(f"ERROR: input not found: {args.records}")
    try:
        tokens = load_schema_tokens(args.schema_tokens)
    except ValueError as exc:
        sys.exit(f"ERROR: --schema-tokens: {exc}")
    out = args.out or REPO / "data/processed/analysis" / f"prov_line_profile_{dt.date.today():%Y%m%d}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)

    def emit(record: dict[str, Any], cho: str, graph: str, emitted: dict[str, str]) -> list[str]:
        return emit_prov_triples(record, cho, graph, emitted, tokens=tokens)

    try:
        records, duplicates, total, lines_by_key, distinct_by_key = profile(args.records, args.limit, emit)
    except UnknownSourceTypeError as exc:
        sys.exit(f"ERROR: {exc}")
    if records == 0:
        sys.exit("ERROR: no readable records")
    rows: list[tuple[str, str, int, int | str]] = [
        ("summary", "records", records, ""),
        ("summary", "lines", total, distinct_by_key["__total__"]),
        ("summary", "duplicate_lines_within_record", duplicates, ""),
    ]
    parts = sorted(k for k in lines_by_key if ":" not in k and k != "__total__")
    rows += [("part", k, lines_by_key[k], distinct_by_key[k]) for k in parts]
    rows += [("part_predicate", k, lines_by_key[k], distinct_by_key[k]) for k in sorted(lines_by_key) if ":" in k]
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["kind", "key", "lines", "distinct_lines", "per_record"])
        for kind, key, value, distinct in rows:
            writer.writerow([kind, key, value, distinct, "" if key == "records" else round(value / records, 2)])
    print(f"{records} records, {total} lines → {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
