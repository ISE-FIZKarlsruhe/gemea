"""oracle_event_type_view: oracle CSV for sprint-01 draft 45 (event types from the view field "Ereignis", gemea #54).

Usage:   python -m transform.tools.oracle_event_type_view --base-nq BASE.nq --new-nq NEW.nq
             --base-stats BASE-stats.json --new-stats NEW-stats.json
             --unknown-csv ereignis_unknown_event_records_<date>.csv --paired-csv ereignis_paired_labels_<date>.csv
             --jsonl items.json --divergence-out draft45_divergence_<commit>_<date>.csv
             --base-label f23de69 --new-label <commit> --out draft45_oracle_<commit>_<date>.csv [--force]
         (run from scripts/)
Inputs:  two transform runs (.nq and -stats.json), one at the branch base and one with draft 45; the [SQL] CSVs of
         ereignis_unknown_event_records.sql and ereignis_paired_labels.sql over the same subset (their "All" rows).
         --jsonl is the transformed input: the known divergence from the SQL (the SQL counts distinct Event nodes,
         the transform list entries) is computed per record by rerunning the derivation with the
         Event list reduced to distinct abouts.
Outputs: the oracle CSV, columns measure, scope, <base-label>, <new-label>, expected, match; the run counters are
         expected to equal SQL + the listed divergences. The divergence CSV: obj_id, counter, list_entries,
         distinct_nodes, delta. Exit 0 when every row with an expectation matches, 1 when one does not or on an
         error, 2 on a usage error.
Deps:    Python 3.9+; the transform package (prefix expansion and the lookup paths).
Assumes: N-Quads lines end in "<graph> ."; IRIs hold no blank. graph/mocho may change only in the predicates the
         spec names (§D): lido_event_types.csv cells, the role lookup's members and hub fallbacks, dcterms:contributor,
         dcterms:spatial, the time-span node lines (mocho:hasTimeSpan, edm:begin, edm:end, rdf:type edm:TimeSpan).
         Memory holds per-predicate counters only; the files are streamed.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from transform.constants import CONFIG_DIR, DEFAULT_EREIGNIS, DEFAULT_ROLE_LOOKUP, EVENT_TYPE_VIEW_KEYS
from transform.emitters import rdf_with_view_event_types
from transform.loaders import load_ereignis_event_types
from transform.utils import _expand_prefix, coerce_list, get_object_id

GRAPH_BASE = "https://gemea.ise.fiz-karlsruhe.de/graph/"
GRAPHS = tuple(f"<{GRAPH_BASE}{name}>" for name in ("ddbedm", "mocho", "prov"))
GRAPH_MOCHO = GRAPHS[1]
RDF_TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
EDM_TIMESPAN = "<http://www.europeana.eu/schemas/edm/TimeSpan>"
FIXED_ALLOWED = (
    "http://purl.org/dc/terms/contributor",
    "http://purl.org/dc/terms/spatial",
    "https://w3id.org/mocho#hasTimeSpan",
    "http://www.europeana.eu/schemas/edm/begin",
    "http://www.europeana.eu/schemas/edm/end",
)
LIDO_COLUMNS = ("rdam_agent_prop", "rdaw_agent_prop", "rico_agent_prop", "dc_agent_fallback",
                "rdam_place_prop", "rdaw_place_prop", "dc_place_fallback")
ROLE_COLUMNS = ("rda_member", "hub_fallback")
# stats blocks the spec lets change (§D) besides the new event_type_view block
# (dispatch/dc_agent_iri_rerouted counts dcterms:contributor lines; gnd_scheme_rewritten counts lines with a GND IRI)
STATS_CHANGING = ("records/event_type_view", "records/timespan", "records/contributor_event", "records/agent_roles",
                  "triples", "mocho_vocab", "dispatch/dc_agent_iri_rerouted", "dispatch/gnd_scheme_rewritten")
STATS_SKIP = ("run",)                                   # timestamp, input path, elapsed time
STATS_SKIP_PATHS = ("records/agent_roles/lookup",)      # checkout path of the role lookup
HEX_DIGITS = 16


@dataclass
class RunScan:
    """Per-graph line counts and ordered hashes, and graph/mocho line counts per predicate."""

    lines: Counter[str] = field(default_factory=Counter)
    hashes: dict[str, Any] = field(default_factory=dict)
    mocho_preds: Counter[str] = field(default_factory=Counter)
    mocho_types: Counter[str] = field(default_factory=Counter)   # rdf:type objects in graph/mocho

    def sha(self, graph: str) -> str:
        h = self.hashes.get(graph)
        return h.hexdigest()[:HEX_DIGITS] if h is not None else ""


def scan_run(path: Path) -> RunScan:
    """Stream one .nq file."""
    scan = RunScan()
    with open(path, "rb") as fh:
        for raw in fh:
            body = raw.rstrip(b"\n")
            if not body.endswith(b"> ."):
                continue
            graph = body[body.rindex(b" <", 0, len(body) - 2) + 1:-2].decode()
            scan.lines[graph] += 1
            scan.hashes.setdefault(graph, hashlib.sha256()).update(raw)
            if graph != GRAPH_MOCHO:
                continue
            _subject, pred, rest = body.decode().split(" ", 2)
            scan.mocho_preds[pred] += 1
            if pred == RDF_TYPE:
                scan.mocho_types[rest.rsplit(" <", 1)[0]] += 1
    return scan


def allowed_predicates(lido_path: Path, role_path: Path) -> set[str]:
    """The graph/mocho predicates draft 45 may change, as N-Triples IRIs."""
    iris = set(FIXED_ALLOWED)
    for path, columns in ((lido_path, LIDO_COLUMNS), (role_path, ROLE_COLUMNS)):
        with open(path, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                for col in columns:
                    cell = (row.get(col) or "").strip()
                    if cell:
                        iris.add(_expand_prefix(cell))
    iris |= {_expand_prefix(dc) for dc in ("dc:contributor", "dc:spatial")}
    return {f"<{iri}>" for iri in iris}


def expected_counters(unknown_csv: Path, paired_csv: Path) -> dict[str, Any]:
    """The run counters the "All" rows of the two [SQL] CSVs predict ."""
    def all_rows(path: Path, part: str) -> list[dict[str, str]]:
        with open(path, newline="", encoding="utf-8") as fh:
            return [r for r in csv.DictReader(fh) if r["part"] == part and r["sector_label"] == "All"]

    (unknown,) = all_rows(unknown_csv, "records")
    (paired,) = all_rows(paired_csv, "records")
    return {
        "records_all_unknown": int(unknown["records_all_unknown"]),
        "records_paired": int(unknown["view_eq_events"]),
        "records_paired (paired_labels)": int(paired["paired_records"]),
        "pairing_skipped_more": int(unknown["view_more"]),
        "pairing_skipped_fewer": int(unknown["view_fewer"]),
        "pairing_skipped_none": int(unknown["view_none"]),
        "events_from_view": int(paired["values_match_de"]),
        "events_no_exact_match": int(paired["values_no_match"]),
        "order_risk_records": int(paired["paired_multi_event_multi_value"]),
        "by_type": {r["concept"]: int(r["n_values"]) for r in all_rows(paired_csv, "concepts")},
    }


def record_divergence(record: dict[str, Any], lookup: dict[str, str]) -> Counter[str]:
    """Counters of the record by list entries minus counters by distinct Event abouts (first entry kept)."""
    rdf = (record.get("edm") or {}).get("RDF") or {}
    events = coerce_list(rdf.get("Event"))
    seen: set[Any] = set()
    distinct = []
    for event in events:
        key = event.get("about") if isinstance(event, dict) else id(event)
        if key not in seen:
            seen.add(key)
            distinct.append(event)
    if len(distinct) == len(events):
        return Counter()
    by_entry: Counter[str] = Counter()
    by_node: Counter[str] = Counter()
    rdf_with_view_event_types(rdf, record.get("view"), lookup, by_entry)
    rdf_with_view_event_types({**rdf, "Event": distinct}, record.get("view"), lookup, by_node)
    delta = Counter(by_entry)
    delta.subtract(by_node)
    return Counter({k: v for k, v in delta.items() if v})


def scan_divergence(jsonl: Path, lookup: dict[str, str]) -> list[tuple[str, str, int, int, int]]:
    """(obj_id, counter, by list entries, by distinct nodes, delta) for every record and counter that differ."""
    out: list[tuple[str, str, int, int, int]] = []
    with open(jsonl, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            record = json.loads(line)
            delta = record_divergence(record, lookup)
            if not delta:
                continue
            rdf = record["edm"]["RDF"]
            by_entry: Counter[str] = Counter()
            rdf_with_view_event_types(rdf, record.get("view"), lookup, by_entry)
            obj_id = get_object_id(record) or "?"
            for key in sorted(delta):
                out.append((obj_id, key, by_entry[key], by_entry[key] - delta[key], delta[key]))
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


def _flat(block: Any, prefix: str) -> dict[str, Any]:
    """A nested stats block as {path: leaf}; a non-dict leaf under its own path."""
    if not isinstance(block, dict):
        return {prefix: block}
    out: dict[str, Any] = {}
    for key, value in block.items():
        out.update(_flat(value, f"{prefix}/{key}"))
    return out


def _get(stats: dict[str, Any], path: str) -> Any:
    node: Any = stats
    for key in path.split("/"):
        node = node.get(key) if isinstance(node, dict) else None
    return node


def build_rows(base: RunScan, new: RunScan, base_stats: dict[str, Any], new_stats: dict[str, Any],
               expected: dict[str, Any], allowed: set[str],
               divergence: list[tuple[str, str, int, int, int]]) -> list[list[Any]]:
    """The oracle rows: measure, scope, base, new, expected, match."""
    rows: list[list[Any]] = []

    def row(measure: str, scope: str, b: Any, n: Any, exp: Any = "") -> None:
        match = "" if exp == "" else ("yes" if str(n) == str(exp) else "no")
        rows.append([measure, scope, b, n, exp, match])

    for graph in GRAPHS:
        if graph == GRAPH_MOCHO:
            row("lines", graph, base.lines[graph], new.lines[graph])
            row("sha256_ordered", graph, base.sha(graph), new.sha(graph))
        else:
            row("lines", graph, base.lines[graph], new.lines[graph], base.lines[graph])
            row("sha256_ordered", graph, base.sha(graph), new.sha(graph), base.sha(graph))

    # graph/mocho: every changed predicate, and whether the spec allows it; rdf:type lines are checked by object
    allowed = allowed | {RDF_TYPE}
    changed = sorted(p for p in set(base.mocho_preds) | set(new.mocho_preds)
                     if base.mocho_preds[p] != new.mocho_preds[p])
    for pred in changed:
        row("mocho_pred_lines", pred, base.mocho_preds[pred], new.mocho_preds[pred],
            "" if pred in allowed else base.mocho_preds[pred])
    for obj in sorted(o for o in set(base.mocho_types) | set(new.mocho_types)
                      if base.mocho_types[o] != new.mocho_types[o]):
        row("mocho_rdf_type_lines", obj, base.mocho_types[obj], new.mocho_types[obj],
            "" if obj == EDM_TIMESPAN else base.mocho_types[obj])
    row("mocho_preds_changed_outside_spec", "graph/mocho", 0,
        sum(1 for p in changed if p not in allowed), 0)

    # run counters against the [SQL] CSVs plus the listed divergences (rows event_type_view_sql: the SQL alone)
    delta: Counter[str] = Counter()
    for _obj, key, _entries, _nodes, d in divergence:
        delta[key] += d
    row("divergence_records", "repeated Event entries", "", len({d[0] for d in divergence}))
    block = (new_stats.get("records") or {}).get("event_type_view") or {}
    base_block = (base_stats.get("records") or {}).get("event_type_view") or {}
    for key in EVENT_TYPE_VIEW_KEYS:
        row("event_type_view_sql", key, "", expected[key])
        row("event_type_view", key, base_block.get(key, ""), block.get(key), expected[key] + delta[key])
    row("event_type_view", "records_paired vs paired_labels.paired_records", "", block.get("records_paired"),
        expected["records_paired (paired_labels)"] + delta["records_paired"])
    by_type = block.get("by_type") or {}
    for notation in sorted(set(by_type) | set(expected["by_type"])):
        sql = expected["by_type"].get(notation, 0)
        row("event_type_view_sql_by_type", notation, "", sql)
        row("event_type_view_by_type", notation, "", by_type.get(notation, 0), sql + delta[f"by_type/{notation}"])

    # stats: only the blocks the spec names may change; their deltas are reported
    diffs = stats_diff(base_stats, new_stats)
    outside = [d for d in diffs if not d.startswith(STATS_CHANGING)]
    row("stats_paths_changed_outside_spec", ";".join(outside) or "-", 0, len(outside), 0)
    for prefix in STATS_CHANGING[1:]:
        flat_b, flat_n = _flat(_get(base_stats, prefix), prefix), _flat(_get(new_stats, prefix), prefix)
        for path in sorted(set(flat_b) | set(flat_n)):
            if path in STATS_SKIP_PATHS or flat_b.get(path) == flat_n.get(path):
                continue
            row("stats_delta", path, flat_b.get(path, ""), flat_n.get(path, ""))
    return rows


def preflight(args: argparse.Namespace) -> None:
    for name in ("base_nq", "new_nq", "base_stats", "new_stats", "unknown_csv", "paired_csv", "jsonl"):
        path = getattr(args, name)
        if not path.is_file():
            raise SystemExit(f"ERROR: --{name.replace('_', '-')} {path} not found")
    for out in (args.out, args.divergence_out):
        if out.exists() and not args.force:
            raise SystemExit(f"ERROR: {out} exists; pass --force to overwrite")
        if not out.parent.is_dir():
            raise SystemExit(f"ERROR: output folder {out.parent} does not exist")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("--base-nq", "--new-nq", "--base-stats", "--new-stats", "--unknown-csv", "--paired-csv", "--out",
                 "--jsonl", "--divergence-out"):
        parser.add_argument(name, type=Path, required=True)
    parser.add_argument("--base-label", required=True)
    parser.add_argument("--new-label", required=True)
    parser.add_argument("--lido", type=Path, default=CONFIG_DIR / "lido_event_types.csv")
    parser.add_argument("--role-lookup", type=Path, default=DEFAULT_ROLE_LOOKUP)
    parser.add_argument("--ereignis-lookup", type=Path, default=DEFAULT_EREIGNIS)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        preflight(args)
    except SystemExit as exc:
        print(exc, file=sys.stderr)
        return 1

    with open(args.base_stats, encoding="utf-8") as fh:
        base_stats = json.load(fh)
    with open(args.new_stats, encoding="utf-8") as fh:
        new_stats = json.load(fh)
    divergence = scan_divergence(args.jsonl, load_ereignis_event_types(args.ereignis_lookup))
    rows = build_rows(scan_run(args.base_nq), scan_run(args.new_nq), base_stats, new_stats,
                      expected_counters(args.unknown_csv, args.paired_csv),
                      allowed_predicates(args.lido, args.role_lookup), divergence)

    tmp_div = args.divergence_out.with_suffix(args.divergence_out.suffix + ".tmp")
    with open(tmp_div, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["obj_id", "counter", "list_entries", "distinct_nodes", "delta"])
        writer.writerows(divergence)
    tmp_div.replace(args.divergence_out)

    tmp = args.out.with_suffix(args.out.suffix + ".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["measure", "scope", args.base_label, args.new_label, "expected", "match"])
        writer.writerows(rows)
    tmp.replace(args.out)
    mismatches = [r for r in rows if r[5] == "no"]
    for r in mismatches:
        print(f"MISMATCH {r[0]} {r[1]}: {r[3]} (expected {r[4]})", file=sys.stderr)
    print(f"wrote {len(rows)} rows to {args.out}; {len(mismatches)} mismatches")
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())
