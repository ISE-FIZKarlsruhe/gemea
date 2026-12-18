#!/usr/bin/env python3
# Purpose:  Merge multiple per-worker transform stats JSON files into one combined summary.
# Usage:    python3 scripts/transform/tools/merge_stats.py <OUT_BASE> [--out FILE]
#           OUT_BASE: directory containing s{1..7}/ subdirs with *-stats.json files
#           --out:    output path (default: <OUT_BASE>/combined-stats.json)
# Inputs:   <OUT_BASE>/**/*-stats.json
# Outputs:  combined-stats.json
# Deps:     stdlib only

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

# Draft 51: run-stats keys of the portal view fields, as utils.VIEW_FIELD_STATS / VIEW_FIELD_KEYS (stdlib-only module)
_VIEW_FIELD_STATS = ("view_edition", "view_part_of")
_VIEW_FIELD_KEYS = ("records", "values", "empty_skipped")


def merge_role_blocks(blocks: list) -> "dict | None":
    """Sum the draft 15 agent_roles blocks (copy of transform.agent_roles.merge_role_blocks: this tool is stdlib-only)."""
    present = [b for b in blocks if b]
    if not present:
        return None
    out: dict = {"lookup": present[0].get("lookup"), "values": {}, "pairs_by_source": {},
                 "pairs_role_wins_conflict": 0}
    for b in present:
        for part in ("values", "pairs_by_source"):
            for k, v in b.get(part, {}).items():
                out[part][k] = out[part].get(k, 0) + v
        out["pairs_role_wins_conflict"] += b.get("pairs_role_wins_conflict", 0)
    out["pairs_by_source"] = dict(sorted(out["pairs_by_source"].items()))
    return out


def _add_dict(acc: dict, src: dict) -> None:
    for k, v in src.items():
        if isinstance(v, (int, float)):
            acc[k] = acc.get(k, 0) + v
        elif isinstance(v, dict):
            if k not in acc:
                acc[k] = {}
            _add_dict(acc[k], v)


def merge(paths: list) -> dict:
    records   = defaultdict(int)
    uri_blank: defaultdict[str, int] = defaultdict(int)
    timespan: defaultdict[str, int] = defaultdict(int)
    mocho_iri: defaultdict[str, int] = defaultdict(int)   # draft 18
    agent_res: defaultdict[str, int] = defaultdict(int)   # draft 14
    agent_label: defaultdict[str, int] = defaultdict(int)   # draft 34
    contrib_event: defaultdict[str, int] = defaultdict(int)   # draft 35
    role_blocks: list = []   # draft 15
    timespan_by_sector: dict[str, defaultdict[str, int]] = {}
    view_fields: dict[str, defaultdict[str, int]] = {stat: defaultdict(int) for stat in _VIEW_FIELD_STATS}
    by_mt     = defaultdict(int)
    by_ht     = defaultdict(int)
    errors    = defaultdict(int)
    triples   = defaultdict(int)
    by_graph  = defaultdict(int)
    werk      = defaultdict(int)
    by_class  = defaultdict(int)
    dispatch  = defaultdict(int)
    dclass    = {}   # dispatch sub-dicts (work_classes etc.)
    unmapped: dict[str, int] = {}      # ddbedm fallback maps and dcTermSubject audit (gemea #14)
    unemittable: dict[str, int] = {}
    text_kept: dict[str, int] = {}     # draft 42
    extra: dict[str, Any] = {}
    elapsed   = 0.0
    n_shards  = 0
    stats_level = "none"
    interrupted = False

    for p in paths:
        with open(p) as f:
            s = json.load(f)

        n_shards  += 1
        elapsed   += s.get("run", {}).get("elapsed_s", 0)
        stats_level = s.get("run", {}).get("stats_level", stats_level)
        if s.get("run", {}).get("interrupted"):
            interrupted = True

        r = s.get("records", {})
        records["processed"]          += r.get("processed", 0)
        records["skipped_not_in_ids"] += r.get("skipped_not_in_ids", 0)
        records["uri_sanitized"]      += r.get("uri_sanitized", 0)
        records["uri_split"]          += r.get("uri_split", 0)
        records["uri_about_split"]    += r.get("uri_about_split", 0)
        for k, v in r.get("uri_blank", {}).items():
            uri_blank[k] += v
        for k, v in r.get("mocho_iri", {}).items():
            mocho_iri[k] += v
        for k, v in r.get("agent_resolution", {}).items():
            agent_res[k] += v
        for k, v in r.get("agent_label", {}).items():
            agent_label[k] += v
        for k, v in r.get("contributor_event", {}).items():
            contrib_event[k] += v
        role_blocks.append(r.get("agent_roles"))
        for k, v in r.get("timespan", {}).items():   # drafts 25 and 50: flat counts plus by_sector
            if k == "by_sector":
                for sector, counts in v.items():
                    for name, n in counts.items():
                        timespan_by_sector.setdefault(sector, defaultdict(int))[name] += n
            else:
                timespan[k] += v
        for stat, counts in view_fields.items():   # draft 51; an older shard without the keys adds nothing
            for k, v in r.get(stat, {}).items():
                counts[k] += v
        for k, v in r.get("by_mediatype", {}).items():
            by_mt[k] += v
        for k, v in r.get("by_htype", {}).items():
            by_ht[k] += v
        e = r.get("errors", {})
        errors["json_parse"] += e.get("json_parse", 0)
        errors["transform"]  += e.get("transform", 0)

        t = s.get("triples", {})
        triples["total"] += t.get("total", 0)
        for k, v in t.get("by_graph", {}).items():
            by_graph[k] += v

        w = s.get("werk_staging", {})
        werk["rows"] += w.get("rows", 0)
        for k, v in w.get("by_class", {}).items():
            by_class[k] += v

        _add_dict(unmapped, s.get("ddbedm_unmapped_keys", {}))
        _add_dict(unemittable, s.get("ddbedm_unmapped_unemittable", {}))
        _add_dict(text_kept, s.get("ddbedm_text_with_resource", {}))
        _add_dict(extra, s.get("ddbedm_dcTermSubject_extra", {}))

        d = s.get("dispatch", {})
        for k, v in d.items():
            if isinstance(v, int):
                dispatch[k] += v
            elif isinstance(v, dict):
                if k not in dclass:
                    dclass[k] = defaultdict(int)
                for ck, cv in v.items():
                    dclass[k][ck] += cv

    out = {
        "run": {
            "shards":      n_shards,
            "elapsed_s":   round(elapsed, 1),
            "stats_level": stats_level,
            "interrupted": interrupted,
        },
        "records": {
            "processed":          records["processed"],
            "skipped_not_in_ids": records["skipped_not_in_ids"],
            "by_mediatype": dict(sorted(by_mt.items(), key=lambda x: -x[1])),
            "by_htype":     dict(sorted(by_ht.items(), key=lambda x: -x[1])),
            "uri_sanitized":   records["uri_sanitized"],
            "uri_split":       records["uri_split"],
            "uri_about_split": records["uri_about_split"],
            "uri_blank":       dict(uri_blank),
            "timespan":        {**timespan, "by_sector": {s: dict(c) for s, c in sorted(timespan_by_sector.items())}},
            "mocho_iri":       dict(mocho_iri),
            "agent_resolution": dict(agent_res),
            "agent_label":      dict(agent_label),
            "contributor_event": dict(contrib_event),
            "agent_roles":       merge_role_blocks(role_blocks),
            **{stat: {key: view_fields[stat][key] for key in _VIEW_FIELD_KEYS} for stat in _VIEW_FIELD_STATS},
            "errors": dict(errors),
        },
        "triples": {
            "total":    triples["total"],
            "by_graph": dict(by_graph),
        },
        "werk_staging": {
            "rows":     werk["rows"],
            "by_class": dict(sorted(by_class.items(), key=lambda x: -x[1])),
        },
        "ddbedm_unmapped_keys":        dict(sorted(unmapped.items(), key=lambda x: -x[1])),
        "ddbedm_unmapped_unemittable": dict(sorted(unemittable.items(), key=lambda x: -x[1])),
        "ddbedm_text_with_resource":   dict(sorted(text_kept.items(), key=lambda x: -x[1])),
        "ddbedm_dcTermSubject_extra": {
            "values": extra.get("values", 0),
            "top":    dict(sorted(extra.get("top", {}).items(), key=lambda x: -x[1])[:20]),
        },
    }

    if dclass or dispatch:
        out["dispatch"] = {**dict(dispatch), **{k: dict(v) for k, v in dclass.items()}}

    return out


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Merge per-worker *-stats.json files into a combined summary"
    )
    parser.add_argument("out_base", type=Path,
                        help="Output base directory (searched recursively for *-stats.json)")
    parser.add_argument("--out", type=Path, default=None,
                        help="Output file (default: <out_base>/combined-stats.json)")
    args = parser.parse_args()

    out_path = args.out or args.out_base / f"{args.out_base.name}-stats.json"
    paths = sorted(p for p in args.out_base.rglob("*-stats.json") if p != out_path)
    if not paths:
        print(f"No shard *-stats.json files found under {args.out_base}")
        return

    result = merge(paths)
    with open(out_path, "w") as f:
        json.dump(result, f, indent=2)

    for p in paths:
        p.unlink()

    r = result["records"]
    t = result["triples"]
    print(f"Merged {len(paths)} shards → {out_path}")
    print(f"  records:  {r['processed']:,}  (errors: {sum(r['errors'].values())})")
    print(f"  triples:  {t['total']:,}  {dict(t['by_graph'])}")


if __name__ == "__main__":
    main()
