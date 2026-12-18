"""make_ereignis_lookup: write config/transform/lookup_ereignis_event_type.csv from the LIDO event-type reference.

Usage:   python -m transform.make_ereignis_lookup [--reference PATH] [--out PATH] [--force] [--check]
Inputs:  data/reference/lido-event-types.csv (uri, notation, label_de, definition_en, ...)
Outputs: config/transform/lookup_ereignis_event_type.csv (label,resource), one row per non-empty label_de.
         --check compares the file with what the reference gives and writes nothing.
         Exit 0 = written / up to date, 1 = failure or out of date, 2 = usage error.
Deps:    standard library only.
Assumes: sprint-01 draft 45 (`tgdk-D24 Ereignis as event type`, option A, and its amendment R2): the lookup leaves
         out the unknown-event concept and the six non-indexing concepts. The script keeps that list explicit and
         fails when the reference marks a different set as non-indexing, so a reference update is looked at.
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
from pathlib import Path

from .constants import DEFAULT_EREIGNIS, LIDO_UNKNOWN_EVENT_TYPES, PROJECT_DIR

DEFAULT_REFERENCE = PROJECT_DIR / "data" / "reference" / "lido-event-types.csv"

# R2: their definition_en says "non-indexing concept" or "non-indexing term"
NON_INDEXING = frozenset({"lido00004", "lido00227", "lido00484", "lido00486", "lido00487", "lido01154"})
_NON_INDEXING_MARKS = ("non-indexing concept", "non-indexing term")
HEADER = ("label", "resource")


def read_reference(path: Path) -> list[dict[str, str]]:
    """The reference rows; raises ValueError when a needed column is missing."""
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        missing = {"uri", "notation", "label_de", "definition_en"} - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: missing column(s) {', '.join(sorted(missing))}")
        return list(reader)


def lookup_rows(reference: list[dict[str, str]]) -> list[tuple[str, str]]:
    """(label, resource) rows of rule 4, sorted by resource; raises ValueError on a changed non-indexing set."""
    marked = {r["notation"] for r in reference
              if any(mark in (r.get("definition_en") or "") for mark in _NON_INDEXING_MARKS)}
    if marked != NON_INDEXING:
        raise ValueError(f"non-indexing concepts in the reference {sorted(marked)} differ from the list "
                         f"{sorted(NON_INDEXING)}: check the reference and update NON_INDEXING")
    rows: list[tuple[str, str]] = []
    seen: dict[str, str] = {}
    for r in reference:
        label, uri = (r.get("label_de") or "").strip(), (r.get("uri") or "").strip()
        if not label or not uri or uri in LIDO_UNKNOWN_EVENT_TYPES or r["notation"] in NON_INDEXING:
            continue
        if label in seen:
            raise ValueError(f"label_de {label!r} is on {seen[label]} and {uri}")
        seen[label] = uri
        rows.append((label, uri))
    return sorted(rows, key=lambda row: row[1])


def render(rows: list[tuple[str, str]]) -> str:
    """The CSV text of the lookup."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(HEADER)
    writer.writerows(rows)
    return buf.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--reference", type=Path, default=DEFAULT_REFERENCE)
    parser.add_argument("--out", type=Path, default=DEFAULT_EREIGNIS)
    parser.add_argument("--force", action="store_true", help="overwrite an existing output file")
    parser.add_argument("--check", action="store_true", help="only compare the output file with the reference")
    args = parser.parse_args(argv)

    if not args.reference.is_file():
        print(f"ERROR: reference {args.reference} not found (is data/reference checked out?)", file=sys.stderr)
        return 1
    try:
        text = render(lookup_rows(read_reference(args.reference)))
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.check:
        current = args.out.read_text(encoding="utf-8") if args.out.is_file() else ""
        if current != text:
            print(f"ERROR: {args.out} is out of date; rerun without --check (with --force)", file=sys.stderr)
            return 1
        return 0
    if args.out.exists() and not args.force:
        print(f"ERROR: {args.out} exists; pass --force to overwrite", file=sys.stderr)
        return 1
    tmp = args.out.with_suffix(args.out.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(args.out)
    print(f"wrote {text.count(chr(10)) - 1} rows to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
