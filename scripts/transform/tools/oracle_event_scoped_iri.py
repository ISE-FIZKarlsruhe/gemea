"""oracle_event_scoped_iri: oracle CSV for sprint-01 draft 08 (record-scoped Event IRIs in graph/ddbedm, gemea #12).

Usage:   python -m transform.tools.oracle_event_scoped_iri --base-nq BASE.nq --new-nq NEW.nq
             --base-stats BASE-stats.json --new-stats NEW-stats.json
             --expect-before 75572 --expect-after 158396 [--expect-hasmet 158399]
             --base-label cb7e26e --new-label <commit> --out draft08_oracle_<commit>_<date>.csv [--force]
         (run from scripts/)
Inputs:  two transform runs (.nq and -stats.json), one at the branch base and one with draft 08; the expected
         Event counts come from event_about_forms_<date>.csv (distinct abouts before, Event nodes after).
Outputs: one CSV, columns measure, scope, <base-label>, <new-label>, expected, match; exit 0 when every row with an
         expectation matches, 1 when one does not or on an error, 2 on a usage error.
Deps:    Python 3.9+, standard library only.
Assumes: N-Quads lines end in "<graph> ."; IRIs hold no blank. An Event node is the subject of an rdf:type edm:Event
         line in graph/ddbedm; "32-char" Event IDs are [A-Z0-9]{32}. Memory holds the Event subjects and the
         hasMet / wasPresentAt links to urn:ddbedm: objects (a few hundred thousand terms for Goethe-Faust); the
         files themselves are streamed.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

GRAPH_BASE = "https://gemea.ise.fiz-karlsruhe.de/graph/"
GRAPHS = tuple(f"<{GRAPH_BASE}{name}>" for name in ("ddbedm", "mocho", "prov"))
GRAPH_DDBEDM = GRAPHS[0]
RDF_TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
EDM_EVENT = "<http://www.europeana.eu/schemas/edm/Event>"
HAS_MET = "<http://www.europeana.eu/schemas/edm/hasMet>"
WAS_PRESENT_AT = "<http://www.europeana.eu/schemas/edm/wasPresentAt>"
DDB_ITEM = "<http://www.deutsche-digitale-bibliothek.de/item/"
UNSCOPED_RE = re.compile(r"<urn:ddbedm:([A-Z0-9]{32})>")
SCOPED_RE = re.compile(r"<urn:ddbedm:([A-Z0-9]{32}):([A-Z0-9]{32})>")
SCOPED_ANY_RE = re.compile(r"<urn:ddbedm:([A-Z0-9]{32}):.+>")
STATS_SKIP = ("run",)       # timestamp, input path and elapsed time differ by design
# config paths of the checkout that ran the transform; they differ between worktrees by design
STATS_SKIP_PATHS = ("records/agent_roles/lookup",)
HEX_DIGITS = 16


@dataclass
class RunScan:
    """What one run's .nq file says about the three graphs and the Event nodes."""

    lines: Counter[str] = field(default_factory=Counter)
    ordered: dict[str, Any] = field(default_factory=dict)
    ddbedm_preds: Counter[str] = field(default_factory=Counter)
    event_type_lines: int = 0
    event_subjects: set[str] = field(default_factory=set)
    event_repeats: Counter[str] = field(default_factory=Counter)   # subjects typed edm:Event more than once
    links: list[tuple[str, str, str]] = field(default_factory=list)   # (subject, predicate, object)
    unscoped_terms: Counter[str] = field(default_factory=Counter)      # <urn:ddbedm:<32>> terms, by ID

    def sha(self, graph: str) -> str:
        digest = self.ordered.get(graph)
        return digest.hexdigest()[:HEX_DIGITS] if digest else ""


def split_quad(line: str) -> tuple[str, str, str, str] | None:
    """(subject, predicate, object, graph) of an N-Quads line; None for a line that is not one."""
    if not line.endswith(" ."):
        return None
    head = line[:-2]
    graph_at = head.rfind(" <")
    if graph_at < 0:
        return None
    parts = head[:graph_at].split(" ", 2)
    if len(parts) != 3:
        return None
    return parts[0], parts[1], parts[2], head[graph_at + 1:]


def scan_run(path: Path) -> RunScan:
    """Stream one .nq file into a RunScan."""
    scan = RunScan()
    with path.open(encoding="utf-8") as handle:
        for raw in handle:
            line = raw.rstrip("\n")
            quad = split_quad(line)
            if quad is None:
                continue
            subj, pred, obj, graph = quad
            scan.lines[graph] += 1
            scan.ordered.setdefault(graph, hashlib.sha256()).update(line.encode("utf-8") + b"\n")
            if graph != GRAPH_DDBEDM:
                continue
            scan.ddbedm_preds[pred] += 1
            if pred == RDF_TYPE and obj == EDM_EVENT:
                scan.event_type_lines += 1
                if subj in scan.event_subjects:
                    scan.event_repeats[subj] += 1
                scan.event_subjects.add(subj)
            if pred in (HAS_MET, WAS_PRESENT_AT) and obj.startswith("<urn:ddbedm:"):
                scan.links.append((subj, pred, obj))
            for term in (subj, obj):
                match = UNSCOPED_RE.fullmatch(term)
                if match:
                    scan.unscoped_terms[match.group(1)] += 1
    return scan


def event_ids_32(subjects: set[str]) -> set[str]:
    """The 32-char event IDs of unscoped Event subjects <urn:ddbedm:<id>>."""
    return {m.group(1) for s in subjects if (m := UNSCOPED_RE.fullmatch(s))}


def scoped_32(subjects: set[str]) -> set[str]:
    """Event subjects of the form <urn:ddbedm:<obj>:<event>> with two 32-char IDs."""
    return {s for s in subjects if SCOPED_RE.fullmatch(s)}


def link_checks(scan: RunScan) -> dict[str, int]:
    """Counts of hasMet / wasPresentAt links that point to an Event node of the run, and how many are wrong."""
    out = {"hasmet_to_event": 0, "hasmet_unscoped": 0, "hasmet_other_record": 0,
           "was_present_at_to_event": 0, "was_present_at_unscoped": 0}
    for subj, pred, obj in scan.links:
        if obj not in scan.event_subjects:
            continue
        scoped = SCOPED_ANY_RE.fullmatch(obj)
        if pred == HAS_MET:
            out["hasmet_to_event"] += 1
            if not scoped:
                out["hasmet_unscoped"] += 1
            elif not (subj.startswith(DDB_ITEM) and subj[len(DDB_ITEM):-1] == scoped.group(1)):
                out["hasmet_other_record"] += 1
        else:
            out["was_present_at_to_event"] += 1
            if not scoped:
                out["was_present_at_unscoped"] += 1
    return out


def stats_diff(base: Any, new: Any, path: str = "") -> list[str]:
    """Paths of the stats values that differ (STATS_SKIP top-level keys and STATS_SKIP_PATHS left out)."""
    if path in STATS_SKIP_PATHS:
        return []
    if not (isinstance(base, dict) and isinstance(new, dict)):
        return [] if base == new else [path]
    out: list[str] = []
    for key in sorted(set(base) | set(new)):
        if not path and key in STATS_SKIP:
            continue
        out += stats_diff(base.get(key), new.get(key), f"{path}/{key}" if path else key)
    return out


def build_rows(base: RunScan, new: RunScan, base_stats: dict[str, Any], new_stats: dict[str, Any],
               args: argparse.Namespace) -> list[list[Any]]:
    """The oracle rows: measure, scope, base, new, expected, match."""
    rows: list[list[Any]] = []

    def row(measure: str, scope: str, b: Any, n: Any, expected: Any = "", check_base: bool = False) -> None:
        checked = b if check_base else n
        match = "" if expected == "" else ("yes" if str(checked) == str(expected) else "no")
        rows.append([measure, scope, b, n, expected, match])

    for graph in GRAPHS:
        row("lines", graph, base.lines[graph], new.lines[graph], base.lines[graph])
    for graph in GRAPHS[1:]:
        row("sha256_16_ordered", graph, base.sha(graph), new.sha(graph), base.sha(graph))
    row("sha256_16_ordered", GRAPH_DDBEDM, base.sha(GRAPH_DDBEDM), new.sha(GRAPH_DDBEDM))
    differing = sorted(p for p in set(base.ddbedm_preds) | set(new.ddbedm_preds)
                       if base.ddbedm_preds[p] != new.ddbedm_preds[p])
    row("predicates with a different line count", GRAPH_DDBEDM, "", len(differing), 0)

    base_ids = event_ids_32(base.event_subjects)
    row("distinct unscoped Event subjects, 32-char event ID", GRAPH_DDBEDM, len(base_ids),
        len(event_ids_32(new.event_subjects)), args.expect_before, check_base=True)
    row("distinct scoped Event subjects, 32-char IDs", GRAPH_DDBEDM, len(scoped_32(base.event_subjects)),
        len(scoped_32(new.event_subjects)), args.expect_after)
    row("rdf:type edm:Event lines", GRAPH_DDBEDM, base.event_type_lines, new.event_type_lines,
        base.event_type_lines)
    row("rdf:type edm:Event lines repeating a subject", GRAPH_DDBEDM + "; new: one record lists the event twice",
        sum(base.event_repeats.values()), sum(new.event_repeats.values()))
    row("repeated Event subjects not scoped by a record", GRAPH_DDBEDM, "",
        sum(1 for subj in new.event_repeats if not SCOPED_ANY_RE.fullmatch(subj)), 0)
    row("distinct Event subjects, all forms", GRAPH_DDBEDM, len(base.event_subjects), len(new.event_subjects))

    base_links, new_links = link_checks(base), link_checks(new)
    expect_hasmet = args.expect_hasmet if args.expect_hasmet is not None else ""
    row("edm:hasMet links to an Event node", GRAPH_DDBEDM, base_links["hasmet_to_event"],
        new_links["hasmet_to_event"], expect_hasmet)
    row("edm:hasMet links to an unscoped Event IRI", GRAPH_DDBEDM, base_links["hasmet_unscoped"],
        new_links["hasmet_unscoped"], 0)
    row("edm:hasMet links to another record's Event", GRAPH_DDBEDM, "", new_links["hasmet_other_record"], 0)
    row("edm:wasPresentAt links to an Event node", GRAPH_DDBEDM, base_links["was_present_at_to_event"],
        new_links["was_present_at_to_event"])
    row("edm:wasPresentAt links to an unscoped Event IRI", GRAPH_DDBEDM, base_links["was_present_at_unscoped"],
        new_links["was_present_at_unscoped"], 0)
    left = sum(new.unscoped_terms[i] for i in base_ids)
    row("terms <urn:ddbedm:<base Event ID>> as subject or object", GRAPH_DDBEDM,
        sum(base.unscoped_terms[i] for i in base_ids), left, 0)

    diff = stats_diff(base_stats, new_stats)
    row("stats keys with a different value", "run stats; run left out", "", ";".join(diff) or 0, 0)
    return rows


def write_rows(rows: list[list[Any]], out: Path, base_label: str, new_label: str) -> None:
    tmp = out.with_suffix(out.suffix + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["measure", "scope", base_label, new_label, "expected", "match"])
        writer.writerows(rows)
    tmp.replace(out)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--base-nq", type=Path, required=True)
    parser.add_argument("--new-nq", type=Path, required=True)
    parser.add_argument("--base-stats", type=Path, required=True)
    parser.add_argument("--new-stats", type=Path, required=True)
    parser.add_argument("--expect-before", type=int, required=True,
                        help="distinct 32-char Event abouts at the base (event_about_forms CSV)")
    parser.add_argument("--expect-after", type=int, required=True,
                        help="Event nodes = (record, about) pairs (event_about_forms CSV)")
    parser.add_argument("--expect-hasmet", type=int, default=None,
                        help="edm:hasMet links to an Event node (event_link_properties CSV); optional")
    parser.add_argument("--base-label", required=True)
    parser.add_argument("--new-label", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--force", action="store_true", help="overwrite --out")
    return parser.parse_args(argv)


def preflight(args: argparse.Namespace) -> None:
    for path in (args.base_nq, args.new_nq, args.base_stats, args.new_stats):
        if not path.is_file():
            raise SystemExit(f"ERROR: {path} not found (wrong run folder?)")
    if args.out.exists() and not args.force:
        raise SystemExit(f"ERROR: {args.out} exists (pass --force to overwrite)")
    if not args.out.parent.is_dir():
        raise SystemExit(f"ERROR: {args.out.parent} is not a directory")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    preflight(args)
    base, new = scan_run(args.base_nq), scan_run(args.new_nq)
    base_stats = json.loads(args.base_stats.read_text(encoding="utf-8"))
    new_stats = json.loads(args.new_stats.read_text(encoding="utf-8"))
    rows = build_rows(base, new, base_stats, new_stats, args)
    write_rows(rows, args.out, args.base_label, args.new_label)
    mismatches = sum(1 for r in rows if r[5] == "no")
    print(f"{len(rows)} rows → {args.out}; {mismatches} mismatches")
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())
