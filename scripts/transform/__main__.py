"""
Purpose:    Transform DDB-EDM JSONL records to mocho-aligned N-Quads.
            Produces four named-graph streams: ddbedm (verbatim EDM passthrough),
            mocho (mocho-aligned triples), prov (PROV-O Layer 1), and a DuckDB
            werk_staging table for GND Werk linking (link_gnd_works.py, Phase 0).
            Reference implementation for the mocho ingest pipeline.
Usage:      python -m transform
                [--jsonl FILE] [--ids FILE] [--outdir DIR]
                [--alignment FILE] [--lido FILE] [--role-lookup FILE|none] [--htype FILE]
                [--mediatype FILE] [--audio FILE]
                [--stats LEVEL] [--log-level LEVEL]
                [--limit N] [--total N] [--log-interval N] [--debug]
Inputs:     $GOETHE_FAUST_DIR/data/items-all-goethe-faust.json  JSONL, one record per line
            $GOETHE_FAUST_DIR/data/ids-all-goethe-faust.txt      32-char object IDs, one per line
            config/transform/lookup_class_prop_alignment.csv     (target_class, edm_prop) → target_prop
            config/transform/lido_event_types.csv                lido_uri → agent predicates per WEMI
            config/transform/lookup_agent_role.csv               bracket role string → RDA member / hub (draft 15)
            config/transform/lookup_htype_doco_rico.csv          htype_code → (rdf_type, rst_iris)
            config/transform/lookup_mediatype_class.csv          (sparte, mediatype) → class dispatch row
            config/transform/audio_type2class.json               mt001 dc:type → group (A/B/C)
            GOETHE_FAUST_DIR (env) defaults to the sibling checkout ../goethe-faust; config paths are under the gemea root
Outputs:    output/transform/YYYYMMDD_HHMMSS/               run directory (one per invocation)
              <stem>.nq                                    combined N-Quads (all named graphs)
              <stem>-werk-staging.duckdb                  W-slot staging rows
              <stem>-stats.json                           run statistics
              <stem>-agent-role-dispatch.csv              role predicates per sector, class, source (draft 15)
              <stem>-agent-role-values.csv                role outcomes of creator/contributor values per sector
              <stem>-errors.jsonl                         per-record errors (written live)
              <stem>.log                                  run log
            <stem> is the input filename without extension (e.g. s2 → s2.nq)
Deps:       stdlib only + duckdb (pip install duckdb)
Assumes:    JSONL: one JSON object per line; record structure edm.RDF.*
            All config CSVs present at config/transform/
            Graceful exit on SIGINT/SIGTERM: partial stats and errors are written.
"""

from __future__ import annotations

import argparse
import json
import logging
import signal
import sys
import time
import traceback
from collections import Counter
from datetime import datetime
from pathlib import Path

from .constants import (
    DEFAULT_JSONL, DEFAULT_ALIGNMENT, DEFAULT_LIDO, DEFAULT_ROLE_LOOKUP, DEFAULT_HTYPE, DEFAULT_EREIGNIS,
    DEFAULT_MEDIATYPE, DEFAULT_AUDIO, DEFAULT_OUTPUT_BASE, WERK_STAGING_COLUMNS, DEFAULT_SCHEMA_TOKENS,
    PROV_COUNTER_KEYS,
)
from .utils import (
    get_object_id, _to_curie, URI_BLANK_RULES, nest_timespan_counts, MOCHO_IRI_KEYS, nest_view_field_counts,
    nest_event_type_view_counts, UnknownSourceTypeError,
)
from .loaders import (
    load_ids, load_class_prop_alignment, load_lido_event_types, load_ereignis_event_types,
    load_htype_map, load_mediatype_class, load_audio_type2class, load_pt_cho_links, load_agent_links,
    load_agent_uris,
    load_speech_subject_terms, load_schema_tokens,
)
from .transform import transform_record
from .agent_roles import RoleLookup, add_record_roles, load_role_lookup, role_stats_block, write_role_csvs
from .agent_resolution import CONTRIBUTOR_EVENT_KEYS, AGENT_LABEL_KEYS, AGENT_RESOLUTION_KEYS, DEFAULT_LINK_FORMS, URI_FORMS, AgentLinks


_stop = False


def _load_prov_entities(prov_db: Path) -> dict[str, str]:
    """Shared-node keys of prov.duckdb (uri → entity_type); exit 1 if unreadable or stale (draft 39 rules 8, 9)."""
    try:
        import duckdb
    except ImportError as exc:
        print(f"ERROR: --prov-db {prov_db} unreadable ({exc}); rerun phase 0 or fix the path", file=sys.stderr)
        sys.exit(1)
    from .prescan import StaleProvDbError, check_prov_db
    try:
        conn = duckdb.connect(str(prov_db), read_only=True)
        try:
            check_prov_db(conn, prov_db, require_complete=True)
            rows = conn.execute("SELECT uri, entity_type FROM prov_entities").fetchall()
        finally:
            conn.close()
    except StaleProvDbError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"ERROR: --prov-db {prov_db} unreadable ({exc}); rerun phase 0 or fix the path", file=sys.stderr)
        sys.exit(1)
    return {uri: etype for uri, etype in rows}
# Distinct dcTermSubject extra values kept for the stats "top" list; the total is exact.
_EXTRA_EXAMPLES_MAX = 10_000


def _handle_signal(sig, frame) -> None:
    global _stop
    _stop = True
    print(f"\nSignal {sig} received — stopping after current record ...", file=sys.stderr)


signal.signal(signal.SIGINT,  _handle_signal)
signal.signal(signal.SIGTERM, _handle_signal)


def _fmt_duration(seconds: float) -> str:
    h, r = divmod(int(seconds), 3600)
    m, s = divmod(r, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "merge":
        from .merge import main as _merge_main
        sys.argv = [sys.argv[0]] + sys.argv[2:]
        _merge_main()
        return

    parser = argparse.ArgumentParser(
        description="Transform DDB-EDM JSONL to mocho N-Quads (§8)"
    )

    io = parser.add_argument_group("I/O")
    io.add_argument("--jsonl",  type=Path, default=DEFAULT_JSONL,
                    help="JSONL input file (one DDB-EDM JSON object per line); "
                         "default: $GOETHE_FAUST_DIR/data/items-all-goethe-faust.json")
    io.add_argument("--db",     type=Path, default=None,
                    help="SQLite sector file — reads directly without intermediate JSONL export; "
                         "mutually exclusive with --jsonl")
    io.add_argument("--offset", type=int,  default=0,
                    help="Skip first N rows in SQLite (for parallel workers; use with --db and --limit)")
    io.add_argument("--ids",    type=str,  default=None,
                    help="Path to ID allowlist file (one 32-char DDB ID per line), "
                         "or '-' to read from stdin; omit to process all records")
    io.add_argument("--outdir", type=Path, default=None,
                    help="Output directory; auto-timestamped if omitted "
                         "(default: output/transform/YYYYMMDD_HHMMSS)")
    io.add_argument("--stem", type=str, default=None,
                    help="Output filename stem (overrides the input filename); "
                         "e.g. --stem items-all-goethe-faust → items-all-goethe-faust.nq, etc.")
    io.add_argument("--prov-db", type=Path, default=None,
                    dest="prov_db",
                    help="Read-only prov.duckdb built by prescan.py; pre-loads "
                         "already-emitted PROV-O shared-node URIs so this worker "
                         "skips re-emitting their descriptive triples, and writes no "
                         "shared prov facts (prov-shared.nq holds them). An unreadable or "
                         "older (pre draft 39) file stops the worker with exit 1. "
                         "Omit to run without shared-node dedup.")

    cfg = parser.add_argument_group("Config")
    cfg.add_argument("--alignment", type=Path, default=DEFAULT_ALIGNMENT,
                     help="Property alignment lookup CSV "
                          "(target_class, edm_prop) → mocho property; "
                          "default: config/transform/lookup_class_prop_alignment.csv")
    cfg.add_argument("--lido",      type=Path, default=DEFAULT_LIDO,
                     help="LIDO event type dispatch CSV "
                          "(event URI → agent predicates per WEMI level); "
                          "default: config/transform/lido_event_types.csv")
    cfg.add_argument("--role-lookup", default=str(DEFAULT_ROLE_LOOKUP), dest="role_lookup",
                     help="agent role lookup CSV (bracket role string → RDA member or MOCHO hub, draft 15); "
                          "'none' writes no role lines and no extra dc: literals; "
                          "default: config/transform/lookup_agent_role.csv")
    cfg.add_argument("--htype",     type=Path, default=DEFAULT_HTYPE,
                     help="htype → class lookup CSV "
                          "(htype_code → rdf:type IRIs for §1.1 dispatch); "
                          "default: config/transform/lookup_htype_doco_rico.csv")
    cfg.add_argument("--mediatype", type=Path, default=DEFAULT_MEDIATYPE,
                     help="Mediatype × sector → class lookup CSV "
                          "(sector, mediatype → WEMI class IRIs); "
                          "default: config/transform/lookup_mediatype_class.csv")
    cfg.add_argument("--audio",     type=Path, default=DEFAULT_AUDIO,
                     help="mt001 dc:type → audio group JSON "
                          "(dc:type value → A/B/C group for audio class dispatch); "
                          "default: config/transform/audio_type2class.json")
    cfg.add_argument("--schema-tokens", type=Path, default=DEFAULT_SCHEMA_TOKENS, dest="schema_tokens",
                     help="source.description.record.type → schema token and XSLT label prefix (draft 39); "
                          "a type not in it stops the run with exit 1; "
                          "default: data/reference/ddb-source-schema-tokens.csv")
    cfg.add_argument("--pt-cho-links", type=Path, default=None, dest="pt_cho_links",
                     help="PhysicalThing → CHO link table CSV (physicalthing_id, cho_id, status), "
                          "built offline by SQL; a 'linked' PhysicalThing takes its CHO IRI in graph/mocho. "
                          "Without it: physicalthing/<id> (draft 18)")
    cfg.add_argument("--agent-links", type=Path, default=None, dest="agent_links",
                     help="agent link table (DuckDB, build_agent_link_table.py), read-only: a creator or "
                          "contributor name without a URI whose label has exactly one target takes that IRI in "
                          "graph/mocho (draft 14). Without it: names stay literals")
    cfg.add_argument("--agent-uris", type=Path, default=None, dest="agent_uris",
                     help="corpus agent set (DuckDB, table agent_labels as the prescan writes it), read-only: "
                          "a subject-only check-digit GND candidate of the draft 34 name match is kept only if "
                          "the corpus delivers it as an agent (draft 34 amendment 3). Without it: no candidate "
                          "is dropped")
    cfg.add_argument("--agent-link-forms", default=",".join(DEFAULT_LINK_FORMS), dest="agent_link_forms",
                     help="comma-separated uri_forms of --agent-links that resolve "
                          f"({', '.join(URI_FORMS)}); default: %(default)s")

    run = parser.add_argument_group("Run control")
    run.add_argument("--stats",     choices=["none", "basic", "dispatch", "full"],
                     default="basic",
                     help="Stats verbosity written to transform_stats.json: "
                          "none=nothing written, basic=run/records/triples/werk_staging, "
                          "dispatch=basic+WEMI class counts (recommended for full-corpus runs), "
                          "full=dispatch+per-predicate mocho counts (slow — use with --limit); "
                          "default: basic")
    run.add_argument("--log-level", default="INFO",
                     choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                     dest="log_level",
                     help="Console and file log verbosity; default: INFO")
    run.add_argument("--limit",        type=int, default=None,
                     help="Stop after N records — for smoke-testing and sampling")
    run.add_argument("--total",        type=int, default=None,
                     help="Expected total records — enables ETA in progress log")
    run.add_argument("--log-interval", type=int, default=100_000, dest="log_interval",
                     help="Log a progress line every N records (default: 100000)")
    run.add_argument("--debug",     action="store_true",
                     help="Enable DEBUG logging (shorthand for --log-level DEBUG)")

    args = parser.parse_args()
    if args.debug:
        args.log_level = "DEBUG"

    ts     = datetime.now().strftime("%Y%m%d_%H%M%S")
    outdir = args.outdir or (DEFAULT_OUTPUT_BASE / ts)
    outdir.mkdir(parents=True, exist_ok=True)

    if args.stem:
        stem = args.stem
    elif args.db:
        stem = args.db.stem + (f"-{args.offset}" if args.offset else "")
    else:
        stem = Path(args.jsonl).stem
    out_path    = outdir / f"{stem}.nq"
    werk_path   = outdir / f"{stem}-werk-staging.duckdb"
    stats_path  = outdir / f"{stem}-stats.json"
    role_dispatch_path = outdir / f"{stem}-agent-role-dispatch.csv"
    role_values_path   = outdir / f"{stem}-agent-role-values.csv"
    errors_path = outdir / f"{stem}-errors.jsonl"
    log_path    = outdir / f"{stem}.log"

    logging.basicConfig(
        filename=str(log_path),
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    log = logging.getLogger(__name__)

    log.info("Loading config tables")
    class_prop_align    = load_class_prop_alignment(args.alignment)
    lido_dispatch       = load_lido_event_types(args.lido)
    try:   # draft 45: a bad lookup fails before the first record
        ereignis_lookup = load_ereignis_event_types(DEFAULT_EREIGNIS)
    except (OSError, ValueError) as exc:
        print(f"ERROR: Ereignis lookup {DEFAULT_EREIGNIS}: {exc}", file=sys.stderr)
        sys.exit(1)
    htype_map           = load_htype_map(args.htype)
    mediatype_class_map = load_mediatype_class(args.mediatype)
    audio_type2class    = load_audio_type2class(args.audio)
    try:
        speech_terms = load_speech_subject_terms(args.audio)
    except ValueError as exc:
        print(f"ERROR: --audio {args.audio}: {exc}", file=sys.stderr)
        sys.exit(1)
    log.info("Loaded %d speech subject terms from %s", len(speech_terms), args.audio)
    try:
        schema_tokens = load_schema_tokens(args.schema_tokens)
    except ValueError as exc:
        print(f"ERROR: --schema-tokens: {exc}", file=sys.stderr)
        sys.exit(1)
    log.info("Loaded %d source schema tokens from %s", len(schema_tokens.rows), args.schema_tokens)
    pt_cho_links: dict[str, str] | None = None
    if args.pt_cho_links:
        try:
            pt_cho_links = load_pt_cho_links(args.pt_cho_links)
        except (OSError, ValueError) as exc:
            print(f"ERROR: --pt-cho-links {args.pt_cho_links}: {exc}", file=sys.stderr)
            sys.exit(1)
        log.info("Loaded %d PhysicalThing → CHO links from %s", len(pt_cho_links), args.pt_cho_links)
    agent_links: AgentLinks | None = None
    if args.agent_links:
        forms = tuple(f.strip() for f in args.agent_link_forms.split(",") if f.strip())
        try:
            agent_links = load_agent_links(args.agent_links, forms)
        except (OSError, ValueError) as exc:
            print(f"ERROR: --agent-links {args.agent_links}: {exc}", file=sys.stderr)
            sys.exit(1)
        log.info("Loaded %d agent link labels (T1), %d T4 labels from %s; forms %s",
                 len(agent_links.labels), len(agent_links.t4), args.agent_links, ",".join(forms))

    agent_uris: frozenset[str] | None = None
    agent_uris_rows = 0
    if args.agent_uris:
        try:
            agent_uris, agent_uris_rows = load_agent_uris(args.agent_uris)
        except (OSError, ValueError) as exc:
            print(f"ERROR: --agent-uris {args.agent_uris}: {exc}", file=sys.stderr)
            sys.exit(1)
        log.info("Loaded %d corpus agent URIs (%d check-digit GND keys) from %s",
                 agent_uris_rows, len(agent_uris), args.agent_uris)
    else:
        log.warning("--agent-uris not given: subject-only candidates are not checked")

    role_lookup: RoleLookup | None = None
    if args.role_lookup != "none":
        try:
            role_lookup = load_role_lookup(Path(args.role_lookup))
        except (OSError, ValueError) as exc:
            print(f"ERROR: --role-lookup {args.role_lookup}: {exc}", file=sys.stderr)
            sys.exit(1)
        log.info("Loaded %d agent role strings from %s", len(role_lookup), args.role_lookup)

    ids_set: set[str] | None = None
    if args.ids == "-":
        ids_set = {line.strip() for line in sys.stdin if line.strip()}
    elif args.ids:
        ids_set = load_ids(Path(args.ids))

    try:
        import duckdb
        conn = duckdb.connect(str(werk_path))
    except ImportError:
        log.warning("duckdb not available — werk_staging will not be written")
        conn = None
    if conn is not None:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS werk_staging (
            ddb_obj_id       VARCHAR PRIMARY KEY,
            cho_uri          VARCHAR,
            target_class     VARCHAR,
            dc_title         VARCHAR,
            dc_alternative   VARCHAR[],
            dc_created       VARCHAR,
            creator_uris     VARCHAR[],
            creator_literals VARCHAR[],
            type_group       VARCHAR,
            gnd_classes      VARCHAR[],
            sector           INTEGER,
            htype            VARCHAR,
            has_type         VARCHAR[],
            has_type_label   VARCHAR[],
            dc_date          VARCHAR[],
            dc_issued        VARCHAR[]
        )
    """)
        columns = [row[0] for row in conn.execute("DESCRIBE werk_staging").fetchall()]
        if columns != list(WERK_STAGING_COLUMNS):
            print(f"ERROR: {werk_path} holds a werk_staging table with other columns ({len(columns)}: "
                  f"{', '.join(columns)}); expected {len(WERK_STAGING_COLUMNS)}. Use a fresh --outdir or remove "
                  "the old file.", file=sys.stderr)
            sys.exit(1)

    emitted_entities: dict[str, str] = {}
    if args.prov_db:
        emitted_entities = _load_prov_entities(args.prov_db)
        log.info("Loaded %d prov entities from %s", len(emitted_entities), args.prov_db)

    stats_level = args.stats

    stats:  Counter = Counter()

    class_counts: dict[str, Counter] = {"W": Counter(), "E": Counter(), "M": Counter(), "": Counter()}
    mt_dist:         Counter = Counter()
    uri_blank:       Counter = Counter()   # draft 43: values repaired per rule R1–R7
    timespan:        Counter = Counter()   # drafts 25 and 50: time-span nodes and dangling links
    mocho_iri:       Counter = Counter()   # draft 18: graph/mocho node IRIs for internal IDs
    agent_res:       Counter = Counter()   # draft 14: agent values resolved for graph/mocho
    agent_label:     Counter = Counter()   # draft 34: name matches against the record's Agents
    contrib_event:   Counter = Counter()   # draft 35: contributor event types and properties
    agent_roles: dict = {"dispatch": Counter(), "records": Counter(), "values": Counter()}   # draft 15
    view_fields:     Counter = Counter()   # draft 51: portal view fields "Ausgabe", "Erschienen in"
    event_type_view: Counter[str] = Counter()   # draft 45: event types from the view field "Ereignis"
    ht_dist:         Counter = Counter()
    ddbedm_cls:      Counter = Counter()
    ddbedm_preds:    Counter = Counter()
    mocho_preds_all: Counter = Counter()
    mocho_preds_new: Counter = Counter()
    werk_by_class:   Counter = Counter()
    werk_by_group:   Counter = Counter()
    lang_invalid:    Counter[str] = Counter()
    unmapped_keys:   Counter[str] = Counter()
    text_kept:       Counter[str] = Counter()   # draft 42: values with resource and text, per <EntityType>.<key>
    unemittable:     Counter[str] = Counter()
    subject_extra:   Counter[str] = Counter()   # capped at _EXTRA_EXAMPLES_MAX distinct values
    subject_extra_n  = 0

    start_time = time.monotonic()
    interrupted = False

    def _iter_input():
        if args.db:
            import gzip
            import sqlite3 as _sqlite3
            conn = _sqlite3.connect(str(args.db))
            try:
                q = "SELECT uid, bufgz FROM objs"
                if args.offset:
                    q += f" LIMIT -1 OFFSET {args.offset}"
                for uid, buf in conn.execute(q):
                    try:
                        yield json.dumps(json.loads(gzip.decompress(buf)))
                    except Exception as exc:
                        log.warning("%s uid=%s: %s", args.db.name, uid, exc)
                        yield ""
            finally:
                conn.close()
        else:
            with open(args.jsonl, encoding="utf-8") as f:
                yield from f

    with open(out_path, "w", encoding="utf-8") as out, \
         open(errors_path, "w", encoding="utf-8") as err_fh:

        for line_no, raw in enumerate(_iter_input(), 1):
            if _stop:
                interrupted = True
                log.warning("Interrupted at line %d — writing partial output", line_no)
                break

            raw = raw.strip()
            if not raw:
                continue
            if args.limit and line_no > args.limit:
                break

            try:
                record = json.loads(raw)
            except json.JSONDecodeError as exc:
                entry = {"line": line_no, "issue": f"JSON parse error: {exc}"}
                err_fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
                stats["json_errors"] += 1
                continue

            obj_id = get_object_id(record) or f"line:{line_no}"
            try:
                streams, werk_row, dispatch_info, pred_info = transform_record(
                    record, ids_set,
                    mediatype_class_map, htype_map, audio_type2class,
                    class_prop_align, lido_dispatch,
                    emitted_entities=emitted_entities, pt_cho_links=pt_cho_links,
                    agent_links=agent_links, role_lookup=role_lookup, speech_terms=speech_terms,
                    ereignis_lookup=ereignis_lookup,
                    tokens=schema_tokens, skip_prov_facts=bool(args.prov_db), agent_uris=agent_uris,
                )
            except UnknownSourceTypeError as exc:
                # draft 39 rule 4: a configuration error, not a record error; the output stays incomplete
                print(f"ERROR: record {obj_id}: {exc}", file=sys.stderr)
                sys.exit(1)
            except Exception as exc:
                entry = {
                    "id":        obj_id,
                    "issue":     str(exc),
                    "traceback": traceback.format_exc(),
                }
                err_fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
                stats["record_errors"] += 1
                continue

            if not streams:
                stats["filtered"] += 1
                continue

            for graph_name, graph_lines in streams.items():
                for nq in graph_lines:
                    out.write(nq + "\n")
                    stats["triples_total"] += 1
                    stats[f"triples_{graph_name}"] += 1

            stats["records_processed"]  += 1
            stats["uri_sanitized"]      += pred_info.get("uri_sanitized",   0)
            stats["uri_split"]          += pred_info.get("uri_split",       0)
            stats["uri_about_split"]    += pred_info.get("uri_about_split", 0)
            uri_blank.update(pred_info.get("uri_blank", {}))
            timespan.update(pred_info.get("timespan", Counter()))
            mocho_iri.update(pred_info.get("mocho_iri", {}))
            agent_res.update(pred_info.get("agent_resolution", {}))
            agent_label.update(pred_info.get("agent_label", {}))
            contrib_event.update(pred_info.get("contributor_event", {}))
            add_record_roles(agent_roles, pred_info.get("agent_roles", {}))
            view_fields.update(pred_info.get("view_fields", Counter()))
            event_type_view.update(pred_info.get("event_type_view", Counter()))
            stats["coord_invalid"]      += pred_info.get("coord_invalid",      0)
            stats["coord_out_of_range"] += pred_info.get("coord_out_of_range", 0)
            lang_invalid.update(pred_info.get("lang_tag_invalid", Counter()))
            unmapped_keys.update(pred_info.get("ddbedm_unmapped_keys", Counter()))
            text_kept.update(pred_info.get("ddbedm_text_with_resource", Counter()))
            unemittable.update(pred_info.get("ddbedm_unmapped_unemittable", Counter()))
            for obj_nt, n in pred_info.get("ddbedm_dcTermSubject_extra", Counter()).items():
                subject_extra_n += n
                if obj_nt in subject_extra or len(subject_extra) < _EXTRA_EXAMPLES_MAX:
                    subject_extra[obj_nt] += n

            if stats_level in ("dispatch", "full"):
                # mt007 records are typed like any record since cls-D52 decision 19; counted, not skipped
                if dispatch_info.get("is_mt007"):
                    stats["records_mt007"] += 1
                if dispatch_info.get("multi_mediatype"):
                    stats["records_multi_mediatype"] += 1
                stats["dispatch_audio_speech_override"] += dispatch_info.get("audio_speech_override", 0)
                if dispatch_info.get("fallback"):
                    stats["dispatch_fallback"] += 1
                elif dispatch_info.get("htype_used"):
                    stats["dispatch_htype"] += 1
                else:
                    stats["dispatch_mediatype"] += 1
                stats["archival_link_rico"]       += dispatch_info.get("archival_link_rico", 0)
                stats["archival_link_unresolved"] += dispatch_info.get("archival_link_unresolved", 0)
                stats["provider_isil_unparsed"]   += dispatch_info.get("provider_isil_unparsed", 0)
                for key in PROV_COUNTER_KEYS:   # draft 39: IRI checks and multi counters of graph/prov
                    stats[key] += dispatch_info.get(key, 0)
                stats["dc_agent_iri_rerouted"]    += sum(dispatch_info.get("dc_agent_iri_rerouted", {}).values())
                stats["gnd_scheme_rewritten"]     += dispatch_info.get("gnd_scheme_rewritten", 0)
                stats["rda_object_variant"]       += dispatch_info.get("rda_object_variant", 0)   # draft 28
                stats["gnd_scheme_duplicate_dropped"] += dispatch_info.get("gnd_scheme_duplicate_dropped", 0)
                stats["dc_identifier_iri_as_anyuri"] += dispatch_info.get("dc_identifier_iri_as_anyuri", 0)
                stats["dc_identifier_internal_id_as_literal"] += dispatch_info.get(
                    "dc_identifier_internal_id_as_literal", 0)

                tc = dispatch_info.get("target_class", "")
                if tc:
                    wemi = dispatch_info.get("wemi", "M")
                    class_counts[wemi][_to_curie(tc)] += 1

                mt = (dispatch_info.get("mediatype", "") or "").split("/")[-1]
                if mt:
                    mt_dist[mt] += 1

                rdf_top = record["edm"]["RDF"]
                cho_raw = rdf_top.get("ProvidedCHO") or {}
                if isinstance(cho_raw, list):
                    cho_raw = cho_raw[0] if cho_raw else {}
                raw_ht = (cho_raw.get("hierarchyType") or "").strip()
                if raw_ht:
                    ht_dist[raw_ht.replace("htype_", "ht")] += 1

                ddbedm_cls.update(pred_info["ddbedm_classes"])
                ddbedm_preds.update(pred_info["ddbedm_preds"])
                mocho_preds_all.update(pred_info["mocho_preds_all"])
                mocho_preds_new.update(pred_info["mocho_preds_new"])

            if werk_row and conn is not None:
                conn.execute(
                    "INSERT OR REPLACE INTO werk_staging VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    [
                        werk_row["ddb_obj_id"],
                        werk_row["cho_uri"],
                        werk_row["target_class"],
                        werk_row["dc_title"],
                        werk_row["dc_alternative"],
                        werk_row["dc_created"],
                        werk_row["creator_uris"],
                        werk_row["creator_literals"],
                        werk_row["type_group"],
                        werk_row["gnd_classes"],
                        werk_row["sector"],
                        werk_row["htype"],
                        werk_row["has_type"],
                        werk_row["has_type_label"],
                        werk_row["dc_date"],
                        werk_row["dc_issued"],
                    ],
                )
                stats["werk_staging_rows"] += 1
                werk_by_class[_to_curie(werk_row["target_class"])] += 1
                werk_by_group[werk_row["type_group"]] += 1

            processed = stats["records_processed"]
            if args.log_interval and processed and processed % args.log_interval == 0:
                elapsed = time.monotonic() - start_time
                rate    = processed / elapsed if elapsed > 0 else 0
                errors  = stats["json_errors"] + stats["record_errors"]
                eta_str = ""
                if args.total and rate > 0:
                    remaining = (args.total - processed) / rate
                    eta_str   = f" | ETA {_fmt_duration(remaining)}"
                total_str = f"/{args.total:,}" if args.total else ""
                log.info(
                    "Progress: %s%s records | triples %d | errors %d"
                    " | %.0f rec/s | elapsed %s%s",
                    f"{processed:,}", total_str,
                    stats["triples_total"], errors,
                    rate, _fmt_duration(elapsed), eta_str,
                )

    if conn is not None:
        conn.close()

    elapsed_total = time.monotonic() - start_time

    if stats_level != "none":
        stats_out: dict = {
            "run": {
                "timestamp":   ts,
                "input":       str(args.jsonl),
                "stats_level": stats_level,
                "elapsed_s":   round(elapsed_total, 1),
                "interrupted": interrupted,
            },
            "records": {
                "processed":          stats["records_processed"],
                "skipped_not_in_ids": stats["filtered"],
                "by_mediatype": dict(mt_dist.most_common()),
                "by_htype":     dict(ht_dist.most_common()),
                "uri_sanitized":   stats["uri_sanitized"],
                "uri_split":       stats["uri_split"],
                "uri_about_split": stats["uri_about_split"],
                "uri_blank":       {rule: uri_blank[rule] for rule in URI_BLANK_RULES},
                "timespan":        nest_timespan_counts(timespan),
                "mocho_iri":       {key: mocho_iri[key] for key in MOCHO_IRI_KEYS},
                "agent_resolution": {key: agent_res[key] for key in AGENT_RESOLUTION_KEYS},
                "agent_label":      {key: agent_label[key] for key in AGENT_LABEL_KEYS},
                "contributor_event": {key: contrib_event[key] for key in CONTRIBUTOR_EVENT_KEYS},
                "agent_roles":       None if role_lookup is None else role_stats_block(agent_roles,
                                                                                         args.role_lookup),
                **nest_view_field_counts(view_fields),
                "event_type_view": nest_event_type_view_counts(event_type_view),
                "coord_invalid":      stats["coord_invalid"],
                "coord_out_of_range": stats["coord_out_of_range"],
                "lang_tag_invalid":     sum(lang_invalid.values()),
                "lang_tag_invalid_top": dict(lang_invalid.most_common(20)),
                "errors": {
                    "json_parse": stats["json_errors"],
                    "transform":  stats["record_errors"],
                },
            },
            "triples": {
                "total":    stats["triples_total"],
                "by_graph": {
                    "ddbedm": stats["triples_ddbedm"],
                    "mocho":  stats["triples_mocho"],
                    "prov":   stats["triples_prov"],
                },
            },
            # draft 14: the link table this run read (None without --agent-links)
            "agent_links": None if agent_links is None else {
                "path":  str(args.agent_links),
                "forms": sorted(agent_links.forms),
                "build_info": {key: agent_links.build_info.get(key) for key in
                               ("built_at", "script_sha256", "duckdb_version", "rows_link_table",
                                "labels_T1", "labels_T4")},
            },
            # draft 34 amendment 3: the corpus agent set this run read (None without --agent-uris)
            "agent_uris": None if agent_uris is None else {
                "path":            str(args.agent_uris),
                "rows":            agent_uris_rows,
                "check_digit_keys": len(agent_uris),
            },
            "werk_staging": {
                "rows":     stats["werk_staging_rows"],
                "by_class": dict(werk_by_class.most_common()),
                "by_type_group": dict(werk_by_group.most_common()),
            },
            # Unmapped keys emitted under the ddbedm: fallback, per "<EntityType>.<key>" (gemea #14)
            "ddbedm_unmapped_keys":        dict(unmapped_keys.most_common()),
            "ddbedm_unmapped_unemittable": dict(unemittable.most_common()),
            "ddbedm_text_with_resource":   dict(text_kept.most_common()),
            "ddbedm_dcTermSubject_extra": {
                "values": subject_extra_n,
                "top":    dict(subject_extra.most_common(20)),
            },
        }

        if stats_level in ("dispatch", "full"):
            stats_out["dispatch"] = {
                "htype_hits":            stats["dispatch_htype"],
                "mediatype_hits":        stats["dispatch_mediatype"],
                "fallback_d9":           stats["dispatch_fallback"],
                "audio_speech_override": stats["dispatch_audio_speech_override"],
                "records_mt007":         stats["records_mt007"],
                "records_multi_mediatype": stats["records_multi_mediatype"],
                "archival_link_rico":       stats["archival_link_rico"],
                "archival_link_unresolved": stats["archival_link_unresolved"],
                "provider_isil_unparsed":   stats["provider_isil_unparsed"],
                **{key: stats[key] for key in PROV_COUNTER_KEYS},
                "dc_agent_iri_rerouted":    stats["dc_agent_iri_rerouted"],
                "gnd_scheme_rewritten":     stats["gnd_scheme_rewritten"],
                "rda_object_variant":       stats["rda_object_variant"],
                "gnd_scheme_duplicate_dropped": stats["gnd_scheme_duplicate_dropped"],
                "dc_identifier_iri_as_anyuri": stats["dc_identifier_iri_as_anyuri"],
                "dc_identifier_internal_id_as_literal": stats["dc_identifier_internal_id_as_literal"],
                "work_classes":          dict(class_counts["W"].most_common()),
                "expression_classes":    dict(class_counts["E"].most_common()),
                "manifestation_classes": dict(class_counts["M"].most_common()),
                "rico_classes":          dict(class_counts[""].most_common()),
            }
            stats_out["ddbedm_classes"] = dict(ddbedm_cls.most_common())
            stats_out["ddbedm_vocab"]   = {"properties_all": dict(ddbedm_preds.most_common())}
            stats_out["mocho_vocab"]    = {
                "properties_all": dict(mocho_preds_all.most_common()),
                "properties_new": dict(mocho_preds_new.most_common()),
            }

        with open(stats_path, "w", encoding="utf-8") as f:
            json.dump(stats_out, f, indent=2)
        if role_lookup is not None:
            write_role_csvs(agent_roles, role_dispatch_path, role_values_path)

    if unmapped_keys:
        log.warning(
            "ddbedm fallback: %d unmapped keys, %d triples; top: %s",
            len(unmapped_keys), sum(unmapped_keys.values()),
            ", ".join(f"{k}={v}" for k, v in unmapped_keys.most_common(10)),
        )

    status = "Interrupted" if interrupted else "Done"
    log.info(
        "%s: %d records in %s (%.0f rec/s) | triples %d (mocho %d) | errors %d",
        status,
        stats["records_processed"],
        _fmt_duration(elapsed_total),
        stats["records_processed"] / elapsed_total if elapsed_total > 0 else 0,
        stats["triples_total"],
        stats["triples_mocho"],
        stats["record_errors"] + stats["json_errors"],
    )


if __name__ == "__main__":
    main()
