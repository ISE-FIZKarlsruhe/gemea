#!/usr/bin/env python3
"""
Purpose:  Build the files of a GeMeA graphs release from one transform run: one gzipped N-Quads file per
          named graph, SHA-256 checksums, a manifest, a VoID/DCAT description and a copy of the run stats.
Usage:    .venv/bin/python scripts/py/build_graphs_release.py --nq <run>.nq --stats <run>-stats.json \\
              --commit <gemea commit> --input-sha256 <sha256 of the transform input> --outdir releases/<name> \\
              --mocho-version 2.0 --release-date 2026-12-17 [--title TEXT] [--download-base URL] \\
              [--ids <transform input>.json] [--extra FILE ...] [--force] [--dry-run]
          .venv/bin/python scripts/py/build_graphs_release.py --from-sums releases/<name>/SHA256SUMS \\
              --graph-counts <served counts>.csv --outdir releases/<name> --commit <gemea commit> \\
              --mocho-version 2.0 --release-date 2026-12-17 [--title TEXT] [--download-base URL] \\
              [--sparql-endpoint URL] [--landing-page URL] [--sizes FILE] [--force] [--dry-run]
Inputs:   --nq     N-Quads written by the transform (one quad per line, graph IRI last before " ."), read once.
          --stats  the run's <stem>-stats.json.
Outputs:  in --outdir:
            gemea-<graph>.nq.gz   one per graph (graph/ddbedm, graph/mocho, graph/prov, …); not for git
            SHA256SUMS            "<sha256>  <file>" per .nq.gz, as sha256sum -c reads it
            MANIFEST.json         commit, input checksum, MOCHO version and IRIs, lines per graph, files
            void.ttl              VoID + DCAT: one void:Dataset per graph (triples = its quads), one
                                  dcat:Distribution per file with size, media type and SHA-256 (spdx:Checksum),
                                  dcat:downloadURL only when --download-base is given
            run-stats.json        copy of --stats
            gemea-ids.txt.gz      with --ids: the DDB object IDs of the transformed records, one per line,
                                  sorted (C locale), for re-fetching the same record set from the DDB API
          --extra  files already in --outdir (e.g. the gzipped SHACL reports) that get a checksum, a manifest
                   entry and a distribution, like the graph files.
          --ids    the transform input (JSON Lines, one DDB record per line, ID in properties.item-id), read
                   once; its SHA-256 must equal --input-sha256 and its ID count the run's records.processed.
          --from-sums  mode for a release served from the transform's own files (v2.0 full corpus): writes only
                   --outdir/void.ttl, reads no .nq, never touches SHA256SUMS, README.md or gemea-*.nq.gz.
                   Distributions = the SHA256SUMS lines under nq/ or patches/ ending in .nq (checksum from the
                   line, media type application/n-quads, one void:dataDump each with --download-base);
                   subsets = --graph-counts rows with level top or run (column served) plus the two ontology
                   graphs (fixed counts); release void:triples = the row ALL, not the sum of the subsets.
                   Adds publisher, --sparql-endpoint, --landing-page and fixed v2.0 descriptions.
                   --sizes ("<bytes>  <path>", every selected path) adds dcat:byteSize; without it none.
                   --nq, --stats, --input-sha256, --ids, --extra are refused with it (exit 2).
          Exit 0 = written, 1 = failure (e.g. void.ttl exists without --force), 2 = usage error.
Deps:     standard library; the system `sort` for --ids (external sort, bounded memory).
Assumes:  Lines are written to the graph named by their last IRI; a line without a graph IRI is counted and
          left out. The gzip header carries no time or name, so the same lines in the same order give the same
          bytes; the transform's line order can differ between runs (sprint-01 draft 30), so a rebuild is
          compared by its sorted quads, not by checksum. Memory holds only the open gzip writers and counters. An existing outdir file is not
          overwritten unless --force is given. --dry-run counts lines per graph and writes nothing.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from typing import IO, NoReturn

GRAPH_BASE = "https://gemea.ise.fiz-karlsruhe.de/graph/"
MOCHO_ONTOLOGY_IRI = "https://w3id.org/mocho/mocho.owl"                    # MOCHO IRI form B2
MOCHO_VERSION_IRI = "https://w3id.org/mocho/releases/{version}/mocho.owl"  # written by the MOCHO build (ONTBASE = URIBASE)
LICENSE_DATA = "https://creativecommons.org/licenses/by/4.0/"              # LICENSE-DATA of the public repo
DDB = "https://www.deutsche-digitale-bibliothek.de/"
MEDIA_TYPES = {".nq.gz": ("application/n-quads", "application/gzip"),
               ".ttl.gz": ("text/turtle", "application/gzip"),
               ".txt.gz": ("text/plain", "application/gzip"),
               ".nq": ("application/n-quads", "")}
PUBLISHER = "https://www.fiz-karlsruhe.de/"
# --from-sums: the ontology graphs are not in --graph-counts (served counts 2026-12-17)
ONTOLOGY_SUBSETS = {"ontology/mocho": 39606, "ontology/ddbedm": 755}
SUMS_LINE = re.compile(r"([0-9a-f]{64})  (\S+)")
SIZES_LINE = re.compile(r"(\d+)  (\S+)")
# A-Z too: the run graphs carry a UTC stamp (work/20261217T110820Z/rule-span)
GRAPH_NAME = re.compile(r"[A-Za-z0-9/_.-]+")
WORK_PATCH = "Loaded into the endpoint as a patch (patches/gnd-work-links-20261217.nq); not part of the nq/ dump."
DESCRIPTIONS = {
    "mocho": "Includes the mocho:hasCreator patch (patches/mocho-hascreator-20261217.nq).",
    "prov": "Includes the shared provenance (nq/prov-shared.nq) and the Werk-link provenance patch "
            "(patches/gnd-work-links-prov-20261217.nq).",
    "lang-title": "Written by the transform: one dcterms:language link per record to the ISO 639-2 code of a "
                  "well-formed language tag on its literals.",
    "release": "Triple counts are distinct triples served by the SPARQL endpoint on 2026-12-17, after the patches, "
               "distinct across all graphs (the run graphs repeat graph/work); the nq/ files hold the lines "
               "written by the transform, which include duplicates.",
}
FROM_SUMS_ONLY = ("graph_counts", "sizes", "sparql_endpoint", "landing_page")
SPLIT_ONLY = ("nq", "stats", "input_sha256", "ids", "extra")
IDS_NAME = "gemea-ids.txt.gz"
OUTPUT_NAMES = ("SHA256SUMS", "MANIFEST.json", "run-stats.json", "void.ttl", IDS_NAME)
ITEM_ID = re.compile(r"[0-9A-Z]{32}")


def die(message: str, code: int = 1) -> NoReturn:
    """Print an error and exit."""
    print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(code)


def graph_of(line: str) -> str | None:
    """Short graph name (ddbedm, mocho, prov, …) of an N-Quads line, or None if it has no GeMeA graph IRI."""
    body = line.rstrip()
    if not body.endswith(" ."):
        return None
    term = body[:-2].rsplit(" ", 1)[-1]
    if not (term.startswith("<" + GRAPH_BASE) and term.endswith(">")):
        return None
    return term[1 + len(GRAPH_BASE):-1].split("/", 1)[0] or None


def sha256_of(path: Path) -> str:
    """SHA-256 of a file, read in 1 MiB blocks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def split_by_graph(nq: Path, outdir: Path, dry_run: bool) -> tuple[Counter[str], int]:
    """Stream nq once into one gzip per graph (unless dry_run); return lines per graph and lines left out."""
    counts: Counter[str] = Counter()
    skipped = 0
    writers: dict[str, IO[str]] = {}
    # ExitStack closes every per-graph writer, also when reading fails halfway
    with ExitStack() as stack, nq.open(encoding="utf-8") as source:
        for line in source:
            graph = graph_of(line)
            if graph is None:
                skipped += 1
                continue
            counts[graph] += 1
            if dry_run:
                continue
            if graph not in writers:
                path = outdir / f"gemea-{graph}.nq.gz.tmp"
                raw = stack.enter_context(path.open("wb"))
                # mtime=0 and no file name in the gzip header: the same lines give the same bytes
                packed = stack.enter_context(gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0))
                writers[graph] = stack.enter_context(io.TextIOWrapper(packed, encoding="utf-8"))
            writers[graph].write(line if line.endswith("\n") else line + "\n")
    for graph in writers:
        tmp = outdir / f"gemea-{graph}.nq.gz.tmp"
        tmp.rename(outdir / f"gemea-{graph}.nq.gz")  # same directory: rename is atomic
    return counts, skipped


def write_id_list(source: Path, outdir: Path, input_sha256: str, expected: int) -> int:
    """Stream the record IDs of source into outdir/gemea-ids.txt.gz, sorted; return the ID count."""
    digest = hashlib.sha256()
    unsorted = outdir / "gemea-ids.unsorted.tmp"
    count = 0
    with source.open("rb") as handle, unsorted.open("w", encoding="ascii") as ids:
        for number, raw in enumerate(handle, start=1):
            digest.update(raw)
            if not raw.strip():
                continue
            try:
                item_id = json.loads(raw)["properties"]["item-id"]
            except (ValueError, KeyError, TypeError):
                unsorted.unlink()
                die(f"{source} line {number}: no properties.item-id")
            if not isinstance(item_id, str) or not ITEM_ID.fullmatch(item_id):
                unsorted.unlink()
                die(f"{source} line {number}: item-id {item_id!r} is not a 32-character DDB ID")
            ids.write(item_id + "\n")
            count += 1
    if digest.hexdigest() != input_sha256:
        unsorted.unlink()
        die(f"{source}: SHA-256 differs from --input-sha256, so the IDs would not belong to this run")
    if count != expected:
        unsorted.unlink()
        die(f"{source}: {count} IDs, but the run processed {expected} records")
    ordered = outdir / "gemea-ids.sorted.tmp"
    # external sort keeps memory bounded on the full corpus; C locale gives byte order on every system
    subprocess.run(["sort", "-u", "-o", str(ordered), str(unsorted)], check=True,
                   env={**os.environ, "LC_ALL": "C"})
    unsorted.unlink()
    distinct = 0
    target = outdir / f"{IDS_NAME}.tmp"
    with ordered.open("rb") as lines, target.open("wb") as raw_out, \
            gzip.GzipFile(filename="", mode="wb", fileobj=raw_out, mtime=0) as packed:
        for line in lines:
            packed.write(line)
            distinct += 1
    ordered.unlink()
    if distinct != count:
        target.unlink()
        die(f"{source}: {count - distinct} duplicate IDs")
    target.rename(outdir / IDS_NAME)
    return count


def turtle_literal(text: str) -> str:
    """A Turtle string literal with backslash and quote escaped."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def media_type(name: str) -> tuple[str, str]:
    """(media type, compress format) of a release file by its suffix."""
    for suffix, types in MEDIA_TYPES.items():
        if name.endswith(suffix):
            return types
    return ("application/octet-stream", "")


def void_turtle(manifest: dict[str, object], title: str, download_base: str | None, *,
                release_triples: int | None = None, sparql_endpoint: str | None = None,
                landing_page: str | None = None, publisher: str | None = None,
                descriptions: dict[str, str] | None = None, data_dumps: bool = False) -> str:
    """VoID + DCAT description of the release, built only from the manifest.

    The keyword arguments are all off by default, so a call without them gives the output of the split mode.
    release_triples replaces the sum of the subsets; data_dumps adds one void:dataDump per file (needs
    download_base); descriptions maps a graph name, or "release", to a dcterms:description.
    """
    lines_per_graph = manifest["lines_per_graph"]
    files = manifest["files"]
    assert isinstance(lines_per_graph, dict) and isinstance(files, list)
    descriptions = descriptions or {}
    total = release_triples if release_triples is not None else sum(int(n) for n in lines_per_graph.values())
    out = [
        "@prefix void: <http://rdfs.org/ns/void#> .",
        "@prefix dcat: <http://www.w3.org/ns/dcat#> .",
        "@prefix dcterms: <http://purl.org/dc/terms/> .",
        "@prefix spdx: <http://spdx.org/rdf/terms#> .",
        "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .",
        "",
        "<#release> a void:Dataset, dcat:Dataset ;",
        f"    dcterms:title {turtle_literal(title)}@en ;",
        f"    dcterms:issued \"{manifest['release_date']}\"^^xsd:date ;",
        f"    dcterms:license <{LICENSE_DATA}> ;",
        f"    dcterms:source <{DDB}> ;",
        f"    dcterms:conformsTo <{manifest['mocho_version_iri']}> ;",
        "    void:vocabulary <https://w3id.org/mocho#> ;",
        f"    void:triples {total} ;",
        f"    dcterms:hasVersion {turtle_literal(str(manifest['gemea_commit']))} ;",
    ]
    # new <#release> lines go before the subset and distribution lines, so out[-1] still ends the block
    if publisher:
        out.append(f"    dcterms:publisher <{publisher}> ;")
    if landing_page:
        out.append(f"    dcat:landingPage <{landing_page}> ;")
    if sparql_endpoint:
        out.append(f"    void:sparqlEndpoint <{sparql_endpoint}> ;")
    if "release" in descriptions:
        out.append(f"    dcterms:description {turtle_literal(descriptions['release'])}@en ;")
    if data_dumps and download_base:
        out += [f"    void:dataDump <{download_base.rstrip('/')}/{f['name']}> ;" for f in files if isinstance(f, dict)]
    out += [f"    void:subset <{GRAPH_BASE}{g}> ;" for g in sorted(lines_per_graph)]
    out += [f"    dcat:distribution <#{f['name']}> ;" for f in files if isinstance(f, dict)]
    out[-1] = out[-1][:-2] + " ."
    for g, n in sorted(lines_per_graph.items()):
        out += ["", f"<{GRAPH_BASE}{g}> a void:Dataset ;", f"    void:triples {int(n)} ."]
        if g in descriptions:
            out[-1] = out[-1][:-2] + " ;"
            out.append(f"    dcterms:description {turtle_literal(descriptions[g])}@en .")
    for f in files:
        assert isinstance(f, dict)
        mt, compress = media_type(str(f["name"]))
        out += ["", f"<#{f['name']}> a dcat:Distribution ;",
                f"    dcterms:title {turtle_literal(str(f['name']))} ;",
                f"    dcat:mediaType <https://www.iana.org/assignments/media-types/{mt}> ;"]
        if compress:
            out.append(f"    dcat:compressFormat <https://www.iana.org/assignments/media-types/{compress}> ;")
        if download_base:
            out.append(f"    dcat:downloadURL <{download_base.rstrip('/')}/{f['name']}> ;")
        if "bytes" in f:
            out.append(f"    dcat:byteSize \"{int(f['bytes'])}\"^^xsd:nonNegativeInteger ;")
        out += ["    spdx:checksum [ a spdx:Checksum ;",
                "        spdx:algorithm spdx:checksumAlgorithm_sha256 ;",
                f"        spdx:checksumValue \"{f['sha256']}\"^^xsd:hexBinary ] ."]
    return "\n".join(out) + "\n"


def flag(dest: str) -> str:
    """Command-line spelling of an argparse dest."""
    return "--" + dest.replace("_", "-")


def preflight(args: argparse.Namespace) -> None:
    """Check flags, inputs and the output folder before any work; dispatch to the mode's own checks."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.release_date):
        die("--release-date must be YYYY-MM-DD", 2)
    if not re.fullmatch(r"\d+\.\d+(\.\d+)?", args.mocho_version):
        die("--mocho-version must look like 2.0 or 2.0.1", 2)
    if args.download_base:
        args.download_base = args.download_base.rstrip("/") + "/"
    if args.from_sums:
        preflight_from_sums(args)
    else:
        preflight_split(args)


def preflight_from_sums(args: argparse.Namespace) -> None:
    """--from-sums: inputs exist, no split-mode flag, void.ttl absent or --force; deletes nothing."""
    given = [flag(d) for d in SPLIT_ONLY if getattr(args, d)]
    if given:
        die(f"--from-sums does not take {', '.join(given)}", 2)
    if args.graph_counts is None:
        die("--from-sums needs --graph-counts", 2)
    for path in (args.from_sums, args.graph_counts, *([args.sizes] if args.sizes else [])):
        if not path.is_file():
            die(f"input not found: {path}", 2)
    if args.outdir.exists() and not args.outdir.is_dir():
        die(f"--outdir {args.outdir} is not a folder", 2)
    if (args.outdir / "void.ttl").exists() and not args.force:
        die(f"{args.outdir / 'void.ttl'} exists (pass --force to replace)")


def preflight_split(args: argparse.Namespace) -> None:
    """Split mode: required flags, inputs and the output folder, before reading 2+ GB."""
    given = [flag(d) for d in FROM_SUMS_ONLY if getattr(args, d)]
    if given:
        die(f"{', '.join(given)} only go with --from-sums", 2)
    missing = [flag(d) for d in ("nq", "stats", "input_sha256") if getattr(args, d) is None]
    if missing:
        die(f"missing {', '.join(missing)} (required without --from-sums)", 2)
    for path in (args.nq, args.stats, *([args.ids] if args.ids else [])):
        if not path.is_file():
            die(f"input not found: {path}")
    if len(args.input_sha256) != 64 or any(c not in "0123456789abcdef" for c in args.input_sha256):
        die("--input-sha256 must be 64 lowercase hex characters", 2)
    for name in args.extra:
        if "/" in name or name.startswith("gemea-") or not (args.outdir / name).is_file():
            die(f"--extra {name}: give the name of a file already in {args.outdir} (not a gemea-*.nq.gz)", 2)
    if args.dry_run:
        return
    args.outdir.mkdir(parents=True, exist_ok=True)
    existing = [p.name for p in args.outdir.glob("gemea-*.nq.gz")] + \
        [n for n in OUTPUT_NAMES if (args.outdir / n).exists()]
    if existing and not args.force:
        die(f"{args.outdir} already holds {', '.join(sorted(existing))} (pass --force to replace)")
    for pattern in ("gemea-*.nq.gz*", "gemea-ids.*"):
        for stale in args.outdir.glob(pattern):
            stale.unlink()


def read_sums(path: Path) -> dict[str, str]:
    """Path → SHA-256 of a SHA256SUMS file; exit 2 on a malformed line, an unsafe or a duplicate path."""
    sums: dict[str, str] = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        match = SUMS_LINE.fullmatch(line)
        if not match:
            die(f"{path} line {number}: not '<64 lowercase hex>  <path>'", 2)
        digest, name = match.groups()
        if name.startswith("/") or ".." in name.split("/"):
            die(f"{path} line {number}: path {name!r} must be relative, without '..'", 2)
        if name in sums:
            die(f"{path} line {number}: duplicate path {name}", 2)
        sums[name] = digest
    return sums


def select_distributions(sums: dict[str, str]) -> list[str]:
    """The served RDF files: paths under nq/ or patches/ that end in .nq, in SHA256SUMS order."""
    names = [n for n in sums if n.startswith(("nq/", "patches/")) and n.endswith(".nq")]
    for name in names:
        if media_type(name)[0] == "application/octet-stream":
            die(f"{name}: no media type for its extension (add it to MEDIA_TYPES)", 2)
    return names


def read_sizes(path: Path, names: list[str]) -> dict[str, int]:
    """Path → bytes of a '<bytes>  <path>' listing; every selected path must be in it, else exit 2."""
    sizes: dict[str, int] = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        match = SIZES_LINE.fullmatch(line)
        if not match:
            die(f"{path} line {number}: not '<bytes>  <path>'", 2)
        sizes[match.group(2)] = int(match.group(1))
    missing = [n for n in names if n not in sizes]
    if missing:
        die(f"{path}: no size for {len(missing)} selected paths, e.g. {missing[0]}", 2)
    return sizes


def read_graph_counts(path: Path) -> tuple[dict[str, int], int]:
    """Served triples per graph (rows with level top or run) and the ALL total from the counts CSV."""
    counts: dict[str, int] = {}
    total = None
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if not {"graph", "level", "served"} <= set(reader.fieldnames or []):
            die(f"{path}: needs the columns graph, level, served", 2)
        for number, row in enumerate(reader, start=2):
            graph, level, served = row["graph"] or "", row["level"] or "", row["served"] or ""
            if level not in ("top", "run") and graph != "ALL":
                continue
            if not served.isdigit():
                die(f"{path} line {number}: served {served!r} is not an integer", 2)
            if graph == "ALL":
                total = int(served)
                continue
            if not GRAPH_NAME.fullmatch(graph):
                die(f"{path} line {number}: graph name {graph!r} must match [A-Za-z0-9/_.-]+", 2)
            if graph in counts or graph in ONTOLOGY_SUBSETS:
                die(f"{path} line {number}: duplicate graph {graph}", 2)
            counts[graph] = int(served)
    if total is None:
        die(f"{path}: no ALL row for the release total", 2)
    if not counts:
        die(f"{path}: no row with level top or run", 2)
    return {**counts, **ONTOLOGY_SUBSETS}, total


def descriptions_for(graphs: list[str]) -> dict[str, str]:
    """dcterms:description per v2.0 subset and for the release; graph/work and its run graphs share one."""
    found = {g: DESCRIPTIONS[g] for g in graphs if g in DESCRIPTIONS}
    found.update({g: WORK_PATCH for g in graphs if g == "work" or g.startswith("work/")})
    return {**found, "release": DESCRIPTIONS["release"]}


def run_from_sums(args: argparse.Namespace) -> int:
    """--from-sums: write only void.ttl from SHA256SUMS and the served counts; reads no .nq."""
    sums = read_sums(args.from_sums)
    names = select_distributions(sums)
    sizes = read_sizes(args.sizes, names) if args.sizes else {}
    counts, total = read_graph_counts(args.graph_counts)
    if args.dry_run:
        print(json.dumps({"distributions": len(names), "subsets": dict(sorted(counts.items())),
                          "release_triples": total}))
        return 0
    files: list[dict[str, object]] = []
    for name in names:
        entry: dict[str, object] = {"name": name, "sha256": sums[name]}
        if name in sizes:
            entry["bytes"] = sizes[name]
        files.append(entry)
    manifest: dict[str, object] = {
        "lines_per_graph": dict(sorted(counts.items())),
        "files": files,
        "release_date": args.release_date,
        "mocho_version_iri": MOCHO_VERSION_IRI.format(version=args.mocho_version),
        "gemea_commit": args.commit,
    }
    text = void_turtle(manifest, args.title, args.download_base, release_triples=total,
                       sparql_endpoint=args.sparql_endpoint, landing_page=args.landing_page,
                       publisher=PUBLISHER, descriptions=descriptions_for(list(counts)), data_dumps=True)
    args.outdir.mkdir(parents=True, exist_ok=True)
    tmp = args.outdir / "void.ttl.tmp"
    tmp.write_text(text, encoding="utf-8")
    tmp.rename(args.outdir / "void.ttl")  # same directory: rename is atomic
    print(f"wrote {args.outdir / 'void.ttl'}: {len(counts)} subsets, {len(names)} distributions, "
          f"{total} triples")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    # --nq, --stats and --input-sha256 are required without --from-sums; preflight checks that (exit 2)
    parser.add_argument("--nq", type=Path, default=None)
    parser.add_argument("--stats", type=Path, default=None)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--input-sha256", default=None, dest="input_sha256")
    parser.add_argument("--outdir", type=Path, required=True)
    parser.add_argument("--mocho-version", required=True, dest="mocho_version")
    parser.add_argument("--release-date", required=True, dest="release_date")
    parser.add_argument("--title", default="GeMeA graphs (Goethe-Faust corpus)")
    parser.add_argument("--download-base", default=None, dest="download_base")
    parser.add_argument("--ids", type=Path, default=None, help="transform input: write gemea-ids.txt.gz")
    parser.add_argument("--extra", action="append", default=[], help="file in --outdir to checksum and list")
    parser.add_argument("--from-sums", type=Path, default=None, dest="from_sums",
                        help="SHA256SUMS of a served release: write only void.ttl from it and --graph-counts")
    parser.add_argument("--graph-counts", type=Path, default=None, dest="graph_counts",
                        help="CSV with graph, level, served (rows top/run and ALL)")
    parser.add_argument("--sizes", type=Path, default=None, help="'<bytes>  <path>' per selected file")
    parser.add_argument("--sparql-endpoint", default=None, dest="sparql_endpoint")
    parser.add_argument("--landing-page", default=None, dest="landing_page")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true", dest="dry_run")
    args = parser.parse_args(argv)
    preflight(args)
    if args.from_sums:
        return run_from_sums(args)

    # the ID list checks input checksum and record count, so it runs first: a mismatch stops before the split
    ids_count = None
    if args.ids and not args.dry_run:
        records = json.loads(args.stats.read_text(encoding="utf-8")).get("records", {}).get("processed")
        if not isinstance(records, int):
            die(f"{args.stats}: no records.processed to check the ID list against")
        ids_count = write_id_list(args.ids, args.outdir, args.input_sha256, records)

    counts, skipped = split_by_graph(args.nq, args.outdir, args.dry_run)
    if args.dry_run:
        print(json.dumps({"lines_per_graph": dict(sorted(counts.items())), "lines_without_graph": skipped}))
        return 0

    files = sorted(args.outdir.glob("gemea-*.nq.gz"))
    if ids_count is not None:
        files.append(args.outdir / IDS_NAME)
    files += [args.outdir / name for name in sorted(args.extra)]
    sums = {f.name: sha256_of(f) for f in files}
    (args.outdir / "SHA256SUMS").write_text("".join(f"{h}  {n}\n" for n, h in sums.items()), encoding="utf-8")
    shutil.copyfile(args.stats, args.outdir / "run-stats.json")
    manifest = {
        "gemea_commit": args.commit,
        "transform_input_sha256": args.input_sha256,
        "mocho_version": args.mocho_version,
        "mocho_ontology_iri": MOCHO_ONTOLOGY_IRI,
        "mocho_version_iri": MOCHO_VERSION_IRI.format(version=args.mocho_version),
        "release_date": args.release_date,
        "source_nq": args.nq.name,
        "lines_per_graph": dict(sorted(counts.items())),
        "lines_without_graph": skipped,
        "object_ids": ids_count,
        "files": [{"name": f.name, "bytes": f.stat().st_size, "sha256": sums[f.name]} for f in files],
    }
    (args.outdir / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (args.outdir / "void.ttl").write_text(void_turtle(manifest, args.title, args.download_base), encoding="utf-8")
    if skipped:
        print(f"WARNING: {skipped} lines without a GeMeA graph IRI left out", file=sys.stderr)
    print(f"wrote {len(files)} files with checksums, MANIFEST.json, void.ttl, run-stats.json to {args.outdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
