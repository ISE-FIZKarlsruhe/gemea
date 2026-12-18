"""
Purpose:    Merge per-worker transform output shards into combined files.
            Concatenates *.nq shards, merges werk_staging DuckDB tables, sums *-stats.json,
            concatenates *-errors.jsonl and *.log shards.
            Shard files are deleted only after all merges complete without error.
Usage:      python -m transform merge <out_base>
                [--outdir DIR] [--nq PATH] [--db PATH] [--stats PATH] [--errors PATH] [--log PATH]
Inputs:     <out_base>/**/*.nq                   N-Quads shards (one per worker)
            <out_base>/**/*-werk-staging.duckdb  DuckDB werk_staging shards
            <out_base>/**/*-stats.json           per-worker stats JSON files
            <out_base>/**/*-errors.jsonl         per-worker error records
            <out_base>/**/*.log                  per-worker run logs
Outputs:    <out_base>/<stem>.nq                  merged N-Quads (or --nq)
            <outdir>/werk-staging-merged.duckdb  merged werk_staging (or --db); outdir=out_base if omitted
            <outdir>/<stem>-stats.json           merged stats (or --stats)
            <outdir>/<stem>-errors.jsonl         merged errors (or --errors)
            <outdir>/<stem>.log                  merged logs (or --log)
Deps:       stdlib only + duckdb (pip install duckdb) for .duckdb merge
Assumes:    All shards produced by `python -m transform` with compatible --stats level.
            Output files are overwritten if they already exist.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

from .agent_roles import merge_role_blocks, merge_role_csv
# Draft 51: run-stats keys of the portal view fields, as utils.VIEW_FIELD_STATS / VIEW_FIELD_KEYS (stdlib-only module)
_VIEW_FIELD_STATS = ("view_edition", "view_part_of")
_VIEW_FIELD_KEYS = ("records", "values", "empty_skipped")
# Draft 45: flat keys of the event_type_view block, as constants.EVENT_TYPE_VIEW_KEYS
_EVENT_TYPE_VIEW_KEYS = ("records_all_unknown", "records_paired", "pairing_skipped_more", "pairing_skipped_fewer",
                         "pairing_skipped_none", "events_from_view", "events_no_exact_match", "order_risk_records")


def _merge_nq(paths: list[Path], out: Path) -> None:
    with open(out, "w", encoding="utf-8") as fout:
        for p in paths:
            with open(p, encoding="utf-8") as fin:
                for line in fin:
                    fout.write(line)


def _merge_duckdb(paths: list[Path], out: Path) -> int:
    import duckdb
    conn = duckdb.connect(str(out))
    first_columns: list[str] = []
    for i, p in enumerate(paths):
        alias = f"shard_{i}"
        conn.execute(f"ATTACH '{p}' AS {alias} (READ_ONLY)")
        # INSERT … SELECT * is positional: shards of different transform versions must not be mixed
        columns = [row[0] for row in conn.execute(f"DESCRIBE {alias}.werk_staging").fetchall()]
        if i == 0:
            first_columns = columns
        elif columns != first_columns:
            conn.close()
            raise ValueError(f"werk_staging columns of {p} ({len(columns)}) differ from {paths[0]} "
                             f"({len(first_columns)}); rerun the shards with one transform version")
        if i == 0:
            conn.execute(f"CREATE OR REPLACE TABLE werk_staging AS SELECT * FROM {alias}.werk_staging")
        else:
            conn.execute(f"INSERT INTO werk_staging SELECT * FROM {alias}.werk_staging")
        conn.execute(f"DETACH {alias}")
    rows = conn.execute("SELECT COUNT(*) FROM werk_staging").fetchone()[0]
    conn.close()
    return rows


def _merge_stats(paths: list[Path]) -> dict:
    records     = defaultdict(int)
    uri_blank: defaultdict[str, int] = defaultdict(int)
    timespan: defaultdict[str, int] = defaultdict(int)
    mocho_iri: defaultdict[str, int] = defaultdict(int)   # draft 18
    agent_res: defaultdict[str, int] = defaultdict(int)   # draft 14
    agent_label: defaultdict[str, int] = defaultdict(int)   # draft 34
    contrib_event: defaultdict[str, int] = defaultdict(int)   # draft 35
    role_blocks: list = []   # draft 15
    timespan_by_sector: dict[str, defaultdict[str, int]] = {}
    view_fields: dict[str, defaultdict[str, int]] = {stat: defaultdict(int) for stat in _VIEW_FIELD_STATS}
    event_type_view: defaultdict[str, int] = defaultdict(int)   # draft 45
    event_type_by: defaultdict[str, int] = defaultdict(int)
    by_mt       = defaultdict(int)
    by_ht       = defaultdict(int)
    lang_top: defaultdict[str, int] = defaultdict(int)
    errors      = defaultdict(int)
    triples     = defaultdict(int)
    by_graph    = defaultdict(int)
    werk        = defaultdict(int)
    by_class    = defaultdict(int)
    dispatch    = defaultdict(int)
    dclass: dict = {}
    unmapped:    defaultdict[str, int] = defaultdict(int)
    text_kept:   defaultdict[str, int] = defaultdict(int)   # draft 42
    unemittable: defaultdict[str, int] = defaultdict(int)
    extra_top:   defaultdict[str, int] = defaultdict(int)
    extra_n     = 0
    run_inputs: dict[str, object] = {}   # agent_links, agent_uris: the same in every shard of one run
    elapsed     = 0.0
    stats_level = "none"
    interrupted = False

    for p in paths:
        with open(p) as f:
            s = json.load(f)

        elapsed     += s.get("run", {}).get("elapsed_s", 0)
        stats_level  = s.get("run", {}).get("stats_level", stats_level)
        if s.get("run", {}).get("interrupted"):
            interrupted = True

        for block in ("agent_links", "agent_uris"):
            if block in s:
                if block in run_inputs and run_inputs[block] != s[block]:
                    raise ValueError(f"{block} of {p} differs from the first shard; rerun the shards with one "
                                     "configuration")
                run_inputs.setdefault(block, s[block])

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
        for k, v in r.get("event_type_view", {}).items():   # draft 45; a shard without the block adds nothing
            if k == "by_type":
                for notation, n in v.items():
                    event_type_by[notation] += n
            else:
                event_type_view[k] += v
        records["coord_invalid"]      += r.get("coord_invalid", 0)
        records["coord_out_of_range"] += r.get("coord_out_of_range", 0)
        records["lang_tag_invalid"]   += r.get("lang_tag_invalid", 0)
        for k, v in r.get("lang_tag_invalid_top", {}).items():
            lang_top[k] += v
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

        for k, v in s.get("ddbedm_unmapped_keys", {}).items():
            unmapped[k] += v
        for k, v in s.get("ddbedm_unmapped_unemittable", {}).items():
            unemittable[k] += v
        for k, v in s.get("ddbedm_text_with_resource", {}).items():
            text_kept[k] += v
        x = s.get("ddbedm_dcTermSubject_extra", {})
        extra_n += x.get("values", 0)
        for k, v in x.get("top", {}).items():
            extra_top[k] += v

        d = s.get("dispatch", {})
        for k, v in d.items():
            if isinstance(v, int):
                dispatch[k] += v
            elif isinstance(v, dict):
                if k not in dclass:
                    dclass[k] = defaultdict(int)
                for ck, cv in v.items():
                    dclass[k][ck] += cv

    result: dict = {
        "run": {
            "shards":      len(paths),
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
            "event_type_view": {**{key: event_type_view[key] for key in _EVENT_TYPE_VIEW_KEYS},
                                "by_type": dict(sorted(event_type_by.items()))},
            "coord_invalid":      records["coord_invalid"],
            "coord_out_of_range": records["coord_out_of_range"],
            "lang_tag_invalid": records["lang_tag_invalid"],
            # Sum of the per-shard top lists: exact for values in every shard's top 20.
            "lang_tag_invalid_top": dict(sorted(lang_top.items(), key=lambda x: -x[1])[:20]),
            "errors": dict(errors),
        },
        "triples": {
            "total":    triples["total"],
            "by_graph": dict(by_graph),
        },
        **run_inputs,
        "werk_staging": {
            "rows":     werk["rows"],
            "by_class": dict(sorted(by_class.items(), key=lambda x: -x[1])),
        },
        "ddbedm_unmapped_keys":        dict(sorted(unmapped.items(), key=lambda x: -x[1])),
        "ddbedm_unmapped_unemittable": dict(sorted(unemittable.items(), key=lambda x: -x[1])),
        "ddbedm_text_with_resource":   dict(sorted(text_kept.items(), key=lambda x: -x[1])),
        # Sum of the per-shard top lists, like lang_tag_invalid_top.
        "ddbedm_dcTermSubject_extra": {
            "values": extra_n,
            "top":    dict(sorted(extra_top.items(), key=lambda x: -x[1])[:20]),
        },
    }
    if dclass or dispatch:
        result["dispatch"] = {**dict(dispatch), **{k: dict(v) for k, v in dclass.items()}}
    return result


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(
        description="Merge per-worker transform shards: .nq, werk_staging, stats"
    )
    parser.add_argument("out_base", type=Path,
                        help="Run directory containing shard subdirectories")
    parser.add_argument("--outdir",  type=Path, default=None,
                        help="Directory for non-.nq outputs (default: same as out_base)")
    parser.add_argument("--nq",      type=Path, default=None,
                        help="Output .nq path (default: <out_base>/combined.nq)")
    parser.add_argument("--db",      type=Path, default=None,
                        help="Output DuckDB path (default: <outdir>/werk-staging-merged.duckdb)")
    parser.add_argument("--stats",   type=Path, default=None,
                        help="Output stats path (default: <outdir>/<stem>-stats.json)")
    parser.add_argument("--errors",  type=Path, default=None,
                        help="Output errors path (default: <outdir>/<stem>-errors.jsonl)")
    parser.add_argument("--log",     type=Path, default=None,
                        help="Output log path (default: <outdir>/<stem>.log)")
    parser.add_argument("--stem",   type=str, default=None,
                        help="Output filename stem (default: outdir basename)")
    parser.add_argument("--skip-nq", action="store_true",
                        help="Skip .nq concatenation; merge only stats and werk_staging")
    args = parser.parse_args(argv)

    out_base   = args.out_base
    outdir     = args.outdir or out_base
    stem       = args.stem or outdir.name
    nq_out     = args.nq     or out_base / f"{stem}.nq"
    db_out     = args.db     or outdir / f"{stem}-werk-staging.duckdb"
    stats_out  = args.stats  or outdir / f"{stem}-stats.json"
    errors_out = args.errors or outdir / f"{stem}-errors.jsonl"
    log_out    = args.log    or outdir / f"{stem}.log"

    nq_paths     = sorted(p for p in out_base.rglob("*.nq")                  if p != nq_out)
    db_paths     = sorted(p for p in out_base.rglob("*-werk-staging.duckdb") if p != db_out)
    stats_paths  = sorted(p for p in out_base.rglob("*-stats.json")          if p != stats_out)
    errors_paths = sorted(p for p in out_base.rglob("*-errors.jsonl")        if p != errors_out)
    log_paths    = sorted(p for p in out_base.rglob("*.log")                 if p != log_out)
    role_csvs = {kind: (outdir / f"{stem}-agent-role-{kind}.csv",
                        sorted(p for p in out_base.rglob(f"*-agent-role-{kind}.csv")
                               if p != outdir / f"{stem}-agent-role-{kind}.csv"))
                 for kind in ("dispatch", "values")}   # draft 15

    if not args.skip_nq and not nq_paths:
        print(f"No *.nq shard files found under {out_base}", file=sys.stderr)
        sys.exit(1)

    to_delete: list[Path] = []
    try:
        if args.skip_nq:
            print(f"  .nq:    skipped (--skip-nq)")
        else:
            _merge_nq(nq_paths, nq_out)
            to_delete.extend(nq_paths)
            sz = nq_out.stat().st_size
            print(f"  .nq:    {len(nq_paths)} shards → {nq_out} ({sz / 1_000_000:.1f} MB)")

        if db_paths:
            try:
                rows = _merge_duckdb(db_paths, db_out)
                to_delete.extend(db_paths)
                print(f"  .duckdb: {len(db_paths)} shards → {db_out} ({rows:,} rows)")
            except ImportError:
                print("  .duckdb: duckdb not installed — skipping (shards retained)")
        else:
            print("  .duckdb: no shards found — skipping")

        if stats_paths:
            merged = _merge_stats(stats_paths)
            with open(stats_out, "w") as f:
                json.dump(merged, f, indent=2)
            to_delete.extend(stats_paths)
            r = merged["records"]
            t = merged["triples"]
            print(f"  stats:  {len(stats_paths)} shards → {stats_out} "
                  f"({r['processed']:,} records, {t['total']:,} triples)")
        else:
            print("  stats:  no shards found — skipping")

        for kind, (role_out, role_paths) in role_csvs.items():
            if role_paths:
                n_rows = merge_role_csv(role_paths, role_out)
                to_delete.extend(role_paths)
                print(f"  roles:  {len(role_paths)} {kind} shards → {role_out} ({n_rows:,} rows)")

        if errors_paths:
            _merge_nq(errors_paths, errors_out)
            to_delete.extend(errors_paths)
            n_lines = sum(1 for _ in open(errors_out, encoding="utf-8"))
            print(f"  errors: {len(errors_paths)} shards → {errors_out} ({n_lines:,} error records)")
        else:
            print("  errors: no shards found — skipping")

        if log_paths:
            _merge_nq(log_paths, log_out)
            to_delete.extend(log_paths)
            print(f"  logs:   {len(log_paths)} shards → {log_out}")
        else:
            print("  logs:   no shards found — skipping")

    except Exception as exc:
        print(f"Merge error: {exc} — shard files retained", file=sys.stderr)
        sys.exit(1)

    for p in to_delete:
        p.unlink()
    print(f"Merged and deleted {len(to_delete)} shard files.")
