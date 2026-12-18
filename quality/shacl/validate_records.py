"""validate_records: run the DDB quality shapes on every record, one graph per record.

Usage:   python validate_records.py index --jsonl PATH --transform-src DIR --outdir DIR
                                          [--shapes PATH] [--shard-size N] [--limit N]
                                          [--graphs ddbedm,mocho]
         python validate_records.py run   (same options) [--part I/N] [--keep-going]
         python validate_records.py merge --outdir DIR [--transform-commit SHA]
                                          [--shapes-commit SHA]
Inputs:  --jsonl          DDB records, one JSON object per line (e.g. the Goethe-Faust
                          items-all-goethe-faust.json).
         --transform-src  a directory holding scripts/transform/ and config/transform/ of
                          the transform commit to validate, e.g. made with
                          `git -C gemea archive bd4b265 scripts/transform config | tar -x -C DIR`.
         --shapes         ddb-quality-shapes.shacl.ttl (default: next to this script).
Outputs: in --outdir:
           shards.json                     shard byte offsets, input size and mtime
           parts/<graph>/shard-NNNNN.nt.gz the shard's validation results as N-Triples
           parts/shard-NNNNN.json          the shard's counts (written last = shard done)
           failed.txt                      records the transform could not process
         merge writes, per graph:
           shacl-report-<graph>.ttl.gz     one sh:ValidationReport (N-Triples, valid Turtle)
           shacl-summary-<graph>.csv       one line per inventory row ID
         Parallel: `index` once, then one `run --part I/N` process per part (no shared
         state between processes, so it also runs where process pools are not allowed).
         Exit codes: 0 = done, 1 = failure (or failed records with --keep-going), 2 = usage.
Deps:    pyshacl 0.40 and rdflib 7 (quality/shacl/.venv); the transform's own deps
         (langcodes).
Assumes: - Each record is re-emitted with emitted_entities=None, so every record's graph
           holds its shared Agent, Place, Concept and TimeSpan nodes. The bulk N-Quads
           write those nodes only once, with the first record that uses them, so they
           cannot be split into records (shapes README: one record per data graph).
         - rdflib re-parses every SPARQL text on every call; the parsed queries are cached
           per worker by their text (install_query_cache). Same results, ~17 times faster.
         - Relative IRIs (tokens such as <#/currentLocation/> or <event/creation>) get the
           prefix urn:ddbedm-unresolved: before parsing (shapes README §4 point 1).
         - Each result gets two extra triples: dcterms:identifier = the inventory row ID of
           its shape, dcterms:source = the record's DDB item URI.
         - A row is "not applicable" on a graph when no record has a focus node of its
           shapes (sh:targetClass, sh:targetNode, sh:targetSubjectsOf, sh:targetObjectsOf).
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import logging
import os
import re
import resource
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_SHAPES = HERE / "ddb-quality-shapes.shacl.ttl"
DEFAULT_SHARD_SIZE = 2000
GRAPHS = ("ddbedm", "mocho")
DDB_ITEM = "http://www.deutsche-digitale-bibliothek.de/item/"
SH = "http://www.w3.org/ns/shacl#"
DCTERMS_ID = "http://purl.org/dc/terms/identifier"
DCTERMS_SOURCE = "http://purl.org/dc/terms/source"
SEVERITIES = ("Violation", "Warning", "Info")
# shapes README §4 point 1; CORTEX-08, DDBEDM-16 and DDBEDM-17 rely on this prefix
UNRESOLVED_PREFIX = "urn:ddbedm-unresolved:"
SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")

log = logging.getLogger("validate_records")

# Per-worker state, set by init_worker (one copy per process).
_W: dict = {}


def die(message: str, code: int = 1) -> None:
    """Print an error and exit."""
    print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(code)


# ─── shapes ──────────────────────────────────────────────────────────────────

def shape_rows(shapes) -> dict:
    """Map every shape node (node shapes and the nodes below them) to its row ID.

    A result's sh:sourceShape may be a property shape or a nested shape without
    dcterms:identifier; it belongs to the node shape it is reached from.
    """
    from rdflib import BNode, URIRef
    rows: dict = {}
    for top, row in shapes.subject_objects(URIRef(DCTERMS_ID)):
        rows[top] = str(row)
        todo = [top]
        while todo:
            node = todo.pop()
            for _, obj in shapes.predicate_objects(node):
                if isinstance(obj, BNode) and obj not in rows:
                    rows[obj] = str(row)
                    todo.append(obj)
    return rows


def row_targets(shapes) -> dict[str, dict]:
    """Per row ID: its targets by kind, and whether all its node shapes are deactivated."""
    from rdflib import Literal, URIRef
    out: dict[str, dict] = {}
    for top, row in shapes.subject_objects(URIRef(DCTERMS_ID)):
        entry = out.setdefault(str(row), {"class": set(), "node": set(), "subjects_of": set(),
                                          "objects_of": set(), "active": False})
        for kind, prop in (("class", "targetClass"), ("node", "targetNode"),
                           ("subjects_of", "targetSubjectsOf"), ("objects_of", "targetObjectsOf")):
            entry[kind].update(shapes.objects(top, URIRef(SH + prop)))
        if shapes.value(top, URIRef(SH + "deactivated")) != Literal(True):
            entry["active"] = True
    return out


def targeted_rows(data, targets: dict[str, dict]) -> set[str]:
    """Row IDs that have at least one focus node in the data graph."""
    from rdflib.namespace import RDF
    hit = set()
    for row, t in targets.items():
        if (any(data.value(None, RDF.type, c) is not None for c in t["class"])
                or any((n, None, None) in data or (None, None, n) in data for n in t["node"])
                or any((None, p, None) in data for p in t["subjects_of"] | t["objects_of"])):
            hit.add(row)
    return hit


def install_query_cache() -> None:
    """Cache rdflib's parsed SPARQL by query text (pyshacl re-sends the same texts)."""
    import rdflib.plugins.sparql.processor as processor
    cache: dict = {}

    def query(self, strOrQuery, initBindings=None, initNs=None, base=None, DEBUG=False):
        if isinstance(strOrQuery, str):
            key = (strOrQuery, base,
                   tuple(sorted((str(k), str(v)) for k, v in (initNs or {}).items())))
            if key not in cache:
                cache[key] = processor.translateQuery(processor.parseQuery(strOrQuery),
                                                      base, initNs)
            strOrQuery = cache[key]
        return processor.evalQuery(self.graph, strOrQuery, initBindings, base)

    processor.SPARQLProcessor.query = query


# ─── per record ──────────────────────────────────────────────────────────────

def absolutize_line(line: str) -> str:
    """Put UNRESOLVED_PREFIX in front of every relative IRI term of one N-Quads line.

    rdflib reads `<event/creation> <graph>` as one IRI (shapes README §4 point 1), so
    relative IRIs must become absolute before parsing. Literals are copied unchanged.
    """
    out, i, n = [], 0, len(line)
    while i < n:
        ch = line[i]
        if ch == "<":
            end = line.index(">", i)
            iri = line[i + 1:end]
            if not SCHEME.match(iri):
                iri = UNRESOLVED_PREFIX + iri
            out.append(f"<{iri}>")
            i = end + 1
        elif ch == '"':
            j = i + 1
            while line[j] != '"':
                j += 2 if line[j] == "\\" else 1
            out.append(line[i:j + 1])
            i = j + 1
            if line.startswith("^^<", i):  # datatype IRIs are absolute
                end = line.index(">", i)
                out.append(line[i:end + 1])
                i = end + 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def quads_to_graph(lines: list[str]):
    """Parse one graph's N-Quads lines of one record into a plain rdflib Graph."""
    from rdflib import Dataset, Graph
    ds = Dataset()
    if lines:
        ds.parse(data="\n".join(absolutize_line(ln) for ln in lines), format="nquads")
    graph = Graph()
    for s, p, o, _ in ds.quads():
        graph.add((s, p, o))
    return graph


def result_lines(report, rows: dict, obj_id: str, prefix: str) -> tuple[list[str], Counter]:
    """Turn one pyshacl report graph into N-Triples lines for the merged report.

    Blank nodes are relabelled with a record prefix so that parts can be concatenated;
    every result is linked to the shared _:report node. Returns lines and counts per
    (row, severity).
    """
    from rdflib import BNode, Graph, Literal, URIRef
    from rdflib.namespace import RDF
    sh_result = URIRef(SH + "ValidationResult")
    relabel: dict = {}

    def term(t):
        if isinstance(t, BNode):
            relabel.setdefault(t, BNode(f"{prefix}b{len(relabel)}"))
            return relabel[t]
        return t

    out = Graph()
    counts: Counter = Counter()
    for res in report.subjects(RDF.type, sh_result):
        shape = report.value(res, URIRef(SH + "sourceShape"))
        row = rows.get(shape, "UNKNOWN")
        severity = str(report.value(res, URIRef(SH + "resultSeverity"))).rsplit("#", 1)[-1]
        counts[(row, severity)] += 1
        out.add((BNode("report"), URIRef(SH + "result"), term(res)))
        out.add((term(res), URIRef(DCTERMS_ID), Literal(row)))
        out.add((term(res), URIRef(DCTERMS_SOURCE), URIRef(DDB_ITEM + obj_id)))
    for s, p, o in report:
        if p == URIRef(SH + "conforms") or o == URIRef(SH + "ValidationReport"):
            continue
        if p == URIRef(SH + "result"):
            continue
        out.add((term(s), p, term(o)))
    text = out.serialize(format="nt")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    return lines, counts


def validate_record(raw: str, line_no: int, shard: int) -> dict:
    """Re-emit one record and validate its graphs; return lines and counts per graph."""
    from pyshacl import validate
    record = json.loads(raw)
    streams, *_ = _W["transform_record"](record, None, *_W["config"], emitted_entities=None,
                                         speech_terms=_W["speech_terms"])
    obj_id = _W["get_object_id"](record) or f"line{line_no}"
    out: dict = {"obj_id": obj_id, "graphs": {}}
    for graph_name in _W["graphs"]:
        data = quads_to_graph(streams.get(graph_name, []))
        conforms, report, _ = validate(data, shacl_graph=_W["shapes"], advanced=True,
                                       inference="none")
        lines, counts = result_lines(report, _W["rows"], obj_id, f"s{shard}l{line_no}")
        out["graphs"][graph_name] = {"lines": lines, "counts": counts,
                                     "targeted": targeted_rows(data, _W["targets"])}
    return out


# ─── shards ──────────────────────────────────────────────────────────────────

def init_worker(transform_src: str, shapes_path: str, graphs: tuple[str, ...]) -> None:
    """Load the transform config and the shapes once per worker process."""
    sys.path.insert(0, transform_src)
    from rdflib import Graph
    from scripts.transform import __main__ as tmain
    from scripts.transform.transform import transform_record
    from scripts.transform.utils import get_object_id
    logging.getLogger("rdflib").setLevel(logging.ERROR)
    cfg = Path(transform_src) / "config" / "transform"
    _W["config"] = (
        tmain.load_mediatype_class(cfg / "lookup_mediatype_class.csv"),
        tmain.load_htype_map(cfg / "lookup_htype_doco_rico.csv"),
        tmain.load_audio_type2class(cfg / "audio_type2class.json"),
        tmain.load_class_prop_alignment(cfg / "lookup_class_prop_alignment.csv"),
        tmain.load_lido_event_types(cfg / "lido_event_types.csv"),
    )
    _W["speech_terms"] = tmain.load_speech_subject_terms(cfg / "audio_type2class.json")   # draft 33
    _W["transform_record"] = transform_record
    _W["get_object_id"] = get_object_id
    _W["shapes"] = Graph().parse(shapes_path)
    _W["rows"] = shape_rows(_W["shapes"])
    _W["targets"] = row_targets(_W["shapes"])
    _W["graphs"] = graphs
    install_query_cache()


def shard_paths(outdir: Path, shard: int) -> dict[str, Path]:
    """Output paths of one shard."""
    paths = {g: outdir / "parts" / g / f"shard-{shard:05d}.nt.gz" for g in GRAPHS}
    paths["stats"] = outdir / "parts" / f"shard-{shard:05d}.json"
    return paths


def run_shard(jsonl: str, outdir: str, shard: int, offset: int, count: int,
              keep_going: bool) -> dict:
    """Validate one shard; write its parts atomically, the stats file last."""
    paths = shard_paths(Path(outdir), shard)
    tmp = {k: p.with_name(p.name + ".tmp") for k, p in paths.items()}
    stats: dict = {"shard": shard, "records": 0, "failed": [],
                   "graphs": {g: {"counts": Counter(), "targeted": Counter(), "records_hit": Counter()}
                              for g in _W["graphs"]}}
    handles = {g: gzip.open(tmp[g], "wt", encoding="utf-8") for g in _W["graphs"]}
    try:
        with open(jsonl, "rb") as src:
            src.seek(offset)
            for i in range(count):
                raw = src.readline().decode("utf-8")
                if not raw:
                    break
                line_no = shard * 10**7 + i
                if not raw.strip():
                    continue
                try:
                    res = validate_record(raw, line_no, shard)
                except Exception as exc:  # a bad record must not kill the run
                    if not keep_going:
                        raise
                    stats["failed"].append({"shard": shard, "index": i, "error": repr(exc)})
                    continue
                stats["records"] += 1
                for g, gres in res["graphs"].items():
                    for ln in gres["lines"]:
                        handles[g].write(ln + "\n")
                    gstats = stats["graphs"][g]
                    gstats["counts"].update(gres["counts"])
                    gstats["targeted"].update(gres["targeted"])
                    gstats["records_hit"].update({row for row, _ in gres["counts"]})
    finally:
        for h in handles.values():
            h.close()
    for g in _W["graphs"]:
        os.replace(tmp[g], paths[g])
    serial = {**stats, "graphs": {g: {"counts": {f"{r}|{s}": n for (r, s), n in v["counts"].items()},
                                      "targeted": dict(v["targeted"]),
                                      "records_hit": dict(v["records_hit"])}
                                  for g, v in stats["graphs"].items()}}
    tmp["stats"].write_text(json.dumps(serial), encoding="utf-8")
    os.replace(tmp["stats"], paths["stats"])
    return {"shard": shard, "records": stats["records"], "failed": len(stats["failed"])}


def build_index(jsonl: Path, shard_size: int, limit: int | None) -> list[dict]:
    """Byte offset and record count of every shard (one pass over the input)."""
    shards, offset, n_in_shard, total = [], 0, 0, 0
    start = 0
    with open(jsonl, "rb") as src:
        for line in src:
            if limit is not None and total >= limit:
                break
            if n_in_shard == 0:
                start = offset
            n_in_shard += 1
            total += 1
            offset += len(line)
            if n_in_shard == shard_size:
                shards.append({"shard": len(shards), "offset": start, "count": n_in_shard})
                n_in_shard = 0
    if n_in_shard:
        shards.append({"shard": len(shards), "offset": start, "count": n_in_shard})
    return shards


def load_or_build_index(args) -> list[dict]:
    """Reuse shards.json if the input and settings are unchanged, else stop or build it."""
    st = args.jsonl.stat()
    meta = {"jsonl": str(args.jsonl), "size": st.st_size, "mtime": int(st.st_mtime),
            "shard_size": args.shard_size, "limit": args.limit,
            "graphs": list(args.graphs), "transform_src": str(args.transform_src),
            "shapes": str(args.shapes), "shapes_mtime": int(args.shapes.stat().st_mtime)}
    index_path = args.outdir / "shards.json"
    if index_path.exists():
        saved = json.loads(index_path.read_text(encoding="utf-8"))
        if saved["meta"] != meta:
            die(f"{index_path} was made with other inputs or settings; "
                "use a new --outdir, or delete the old one after checking it")
        return saved["shards"]
    log.info("Indexing %s", args.jsonl)
    shards = build_index(args.jsonl, args.shard_size, args.limit)
    index_path.write_text(json.dumps({"meta": meta, "shards": shards}), encoding="utf-8")
    return shards


# ─── merge ───────────────────────────────────────────────────────────────────

def merge(outdir: Path, transform_commit: str, shapes_commit: str) -> int:
    """Concatenate the parts into one report per graph and write the row summaries."""
    saved = json.loads((outdir / "shards.json").read_text(encoding="utf-8"))
    shards, graphs = saved["shards"], saved["meta"]["graphs"]
    missing = [s["shard"] for s in shards if not shard_paths(outdir, s["shard"])["stats"].exists()]
    if missing:
        die(f"{len(missing)} shards not done (first: {missing[:5]}); rerun `run` first")
    from rdflib import Graph
    targets = row_targets(Graph().parse(saved["meta"]["shapes"]))
    stats = [json.loads(shard_paths(outdir, s["shard"])["stats"].read_text(encoding="utf-8"))
             for s in shards]
    records = sum(s["records"] for s in stats)
    for g in graphs:
        counts, targeted, hit = Counter(), Counter(), Counter()
        for s in stats:
            counts.update(s["graphs"][g]["counts"])
            targeted.update(s["graphs"][g]["targeted"])
            hit.update(s["graphs"][g]["records_hit"])
        write_report(outdir, g, shards, records, sum(counts.values()), transform_commit,
                     shapes_commit)
        write_summary(outdir, g, targets, records, counts, targeted, hit, transform_commit,
                      shapes_commit)
        log.info("%s: %d records, %d results", g, records, sum(counts.values()))
    return 0


def write_report(outdir: Path, graph: str, shards: list[dict], records: int, n_results: int,
                 transform_commit: str, shapes_commit: str) -> None:
    """Write the report head, then append every shard part (gzip members concatenate)."""
    final = outdir / f"shacl-report-{graph}.ttl.gz"
    tmp = final.with_name(final.name + ".tmp")
    comment = (f"GEMEA DDB quality shapes (commit {shapes_commit}) on graph/{graph} of the "
               f"transform at {transform_commit}: {records} records, one record per data graph, "
               f"{n_results} results. Each result carries dcterms:identifier (inventory row ID) "
               f"and dcterms:source (DDB item).")
    head = [
        f"_:report <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <{SH}ValidationReport> .",
        f'_:report <{SH}conforms> "{str(n_results == 0).lower()}"'
        f'^^<http://www.w3.org/2001/XMLSchema#boolean> .',
        f'_:report <http://www.w3.org/2000/01/rdf-schema#comment> {json.dumps(comment)} .',
        f'_:report <http://purl.org/dc/terms/created> "{datetime.now().isoformat(timespec="seconds")}"'
        f'^^<http://www.w3.org/2001/XMLSchema#dateTime> .',
    ]
    with open(tmp, "wb") as out:
        with gzip.open(out, "wt", encoding="utf-8") as gz:
            gz.write("\n".join(head) + "\n")
        for s in shards:
            with open(shard_paths(outdir, s["shard"])[graph], "rb") as part:
                while chunk := part.read(1 << 20):
                    out.write(chunk)
    os.replace(tmp, final)


def write_summary(outdir: Path, graph: str, targets: dict, records: int, counts: Counter,
                  targeted: Counter, hit: Counter, transform_commit: str,
                  shapes_commit: str) -> None:
    """One CSV line per row ID: records checked, targeted, with a result; results by severity."""
    path = outdir / f"shacl-summary-{graph}.csv"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["row_id", "graph", "status", "records_checked", "records_targeted",
                    "records_with_result", "results", "violations", "warnings", "infos",
                    "transform_commit", "shapes_commit"])
        for row in sorted(targets):
            by_sev = {sev: counts.get(f"{row}|{sev}", 0) for sev in SEVERITIES}
            if not targets[row]["active"]:
                status = "deactivated"
            elif targeted.get(row, 0) == 0:
                status = "not applicable"
            else:
                status = "checked"
            w.writerow([row, graph, status, records, targeted.get(row, 0), hit.get(row, 0),
                        sum(by_sev.values()), by_sev["Violation"], by_sev["Warning"],
                        by_sev["Info"], transform_commit, shapes_commit])


# ─── run ─────────────────────────────────────────────────────────────────────

def preflight(args) -> None:
    """Check inputs, the transform source and output writability before any work."""
    if not args.jsonl.is_file():
        die(f"--jsonl {args.jsonl} not found")
    if not (args.transform_src / "scripts" / "transform" / "transform.py").is_file():
        die(f"--transform-src {args.transform_src} has no scripts/transform/transform.py "
            "(make it with git archive, see --help)")
    if not args.shapes.is_file():
        die(f"--shapes {args.shapes} not found")
    for g in args.graphs:
        if g not in GRAPHS:
            die(f"--graphs: unknown graph {g!r} (allowed: {', '.join(GRAPHS)})", 2)
        (args.outdir / "parts" / g).mkdir(parents=True, exist_ok=True)
    if not os.access(args.outdir, os.W_OK):
        die(f"--outdir {args.outdir} not writable")
    try:
        import pyshacl  # noqa: F401
    except ImportError:
        die("pyshacl missing; run with quality/shacl/.venv/bin/python")


def parse_part(text: str) -> tuple[int, int]:
    """Parse --part I/N (1-based) into (I, N)."""
    try:
        i, n = (int(x) for x in text.split("/"))
    except ValueError:
        raise argparse.ArgumentTypeError(f"--part {text!r}: expected I/N, e.g. 2/4")
    if not 1 <= i <= n:
        raise argparse.ArgumentTypeError(f"--part {text!r}: need 1 <= I <= N")
    return i, n


def run(args) -> int:
    """Validate the shards of this part not yet done, one after the other.

    Parallel runs start one process per part (--part 1/4 ... 4/4) after `index`;
    each part takes every N-th shard, so no two processes write the same files.
    """
    preflight(args)
    part, n_parts = args.part
    if n_parts > 1 and not (args.outdir / "shards.json").exists():
        die("run `index` before starting parallel parts", 2)
    shards = load_or_build_index(args)
    mine = [s for s in shards if s["shard"] % n_parts == part - 1]
    todo = [s for s in mine if not shard_paths(args.outdir, s["shard"])["stats"].exists()]
    log.info("part %d/%d: %d shards, %d to do (%d records)", part, n_parts, len(mine),
             len(todo), sum(s["count"] for s in todo))
    init_worker(str(args.transform_src), str(args.shapes), tuple(args.graphs))
    started, done_records, failed = time.monotonic(), 0, 0
    todo_records = sum(s["count"] for s in todo)
    for s in todo:
        res = run_shard(str(args.jsonl), str(args.outdir), s["shard"], s["offset"], s["count"],
                        args.keep_going)
        done_records += res["records"]
        failed += res["failed"]
        elapsed = time.monotonic() - started
        eta = elapsed / max(done_records, 1) * (todo_records - done_records)
        log.info("part %d/%d shard %05d done: %d/%d records | %.0f ms/record | ETA %s",
                 part, n_parts, res["shard"], done_records, todo_records,
                 elapsed / max(done_records, 1) * 1000, time.strftime("%H:%M:%S", time.gmtime(eta)))
    write_failed(args.outdir, shards)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    log.info("part %d/%d done; failed records: %d; peak memory %.0f MB", part, n_parts, failed,
             peak / 1e6)
    return 1 if failed else 0


def write_failed(outdir: Path, shards: list[dict]) -> None:
    """Collect the failed records of all finished shards into failed.txt."""
    lines = []
    for s in shards:
        p = shard_paths(outdir, s["shard"])["stats"]
        if p.exists():
            lines += [json.dumps(f) for f in json.loads(p.read_text(encoding="utf-8"))["failed"]]
    (outdir / "failed.txt").write_text("".join(ln + "\n" for ln in lines), encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Command-line interface."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_run = sub.add_parser("run", help="validate the records shard by shard (resumes)")
    p_index = sub.add_parser("index", help="only write shards.json (before parallel parts)")
    p_run.add_argument("--jsonl", type=Path, required=True)
    p_run.add_argument("--transform-src", type=Path, required=True)
    p_run.add_argument("--outdir", type=Path, required=True)
    p_run.add_argument("--shapes", type=Path, default=DEFAULT_SHAPES)
    p_run.add_argument("--part", type=parse_part, default=(1, 1),
                       help="I/N: this process takes every N-th shard (default 1/1)")
    p_run.add_argument("--shard-size", type=int, default=DEFAULT_SHARD_SIZE)
    p_run.add_argument("--limit", type=int, default=None, help="only the first N records")
    p_run.add_argument("--graphs", type=lambda s: tuple(s.split(",")), default=GRAPHS)
    p_run.add_argument("--keep-going", action="store_true",
                       help="log a record the transform cannot process and continue")
    for opt in ("--jsonl", "--transform-src", "--outdir"):
        p_index.add_argument(opt, type=Path, required=True)
    p_index.add_argument("--shapes", type=Path, default=DEFAULT_SHAPES)
    p_index.add_argument("--shard-size", type=int, default=DEFAULT_SHARD_SIZE)
    p_index.add_argument("--limit", type=int, default=None)
    p_index.add_argument("--graphs", type=lambda s: tuple(s.split(",")), default=GRAPHS)
    p_merge = sub.add_parser("merge", help="write the reports and summaries from the parts")
    p_merge.add_argument("--outdir", type=Path, required=True)
    p_merge.add_argument("--transform-commit", default="unknown")
    p_merge.add_argument("--shapes-commit", default="unknown")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    args = parse_args(argv)
    args.outdir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(),
                                  logging.FileHandler(args.outdir / "validate_records.log")])
    logging.getLogger("rdflib").setLevel(logging.ERROR)
    try:
        if args.cmd == "run":
            return run(args)
        if args.cmd == "index":
            preflight(args)
            log.info("%d shards", len(load_or_build_index(args)))
            return 0
        return merge(args.outdir, args.transform_commit, args.shapes_commit)
    except KeyboardInterrupt:
        log.warning("interrupted; finished shards are kept, rerun `run` to continue")
        return 130


if __name__ == "__main__":
    sys.exit(main())
