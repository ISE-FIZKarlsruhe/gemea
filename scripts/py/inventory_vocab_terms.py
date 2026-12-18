"""inventory_vocab_terms: which vocabulary terms an N-Quads file uses, and where each term is defined.

Usage:   python scripts/py/inventory_vocab_terms.py --input FILE.nq [--input ...] [--vocab FILE.ttl ...]
                                                   --out CSV [--force] [--dry-run]
Inputs:  --input  N-Quads files, one quad per line; streamed. Predicates are counted as properties,
                  objects of rdf:type as classes; urn: IRIs are skipped (GeMeA instance names).
         --vocab  Turtle files of the vocabularies to check against (e.g. provcred.ttl, MLSchema.ttl, mocho.ttl).
Outputs: CSV with columns namespace, term, role, uses, defined_in:
           role       property or class;
           uses       number of quads with the term in that role;
           defined_in names of the --vocab files that give the term an rdf:type, ';'-joined;
                      empty when no --vocab file declares it (standard W3C/DCMI terms are not checked).
         Exit codes: 0 success, 1 failure (missing file, unparsable line or vocab, existing output
         without --force), 2 usage error.
Deps:    Python 3.9+, rdflib (for --vocab only).
Assumes: input is canonical N-Quads as written by rdflib or the GeMeA writers (absolute IRIs in angle
         brackets); the namespace is the IRI up to its last '#' or '/'.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import NoReturn

FIELDS = ["namespace", "term", "role", "uses", "defined_in"]
RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
# subject, predicate, and the object when it is an IRI; literals and blank nodes do not matter here
QUAD = re.compile(r"^(<[^>]*>|_:\S+)\s+<([^>]*)>\s+(?:<([^>]*)>)?")


def die(message: str, code: int = 1) -> NoReturn:
    """Print an error and exit."""
    print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(code)


def split_iri(iri: str) -> tuple[str, str]:
    """Namespace and local name, cut after the last '#' or '/'."""
    cut = max(iri.rfind("#"), iri.rfind("/"))
    return iri[: cut + 1], iri[cut + 1 :]


def read_terms(path: Path) -> Iterator[tuple[str, str]]:
    """Yield (iri, role) for each predicate and each rdf:type object in an N-Quads file."""
    with path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if not line.strip() or line.startswith("#"):
                continue
            match = QUAD.match(line)
            if not match:
                die(f"{path}:{line_no} is not an N-Quads line (convert TriG or Turtle first)")
            predicate, obj = match.group(2), match.group(3)
            yield predicate, "property"
            if predicate == RDF_TYPE and obj and not obj.startswith("urn:"):
                yield obj, "class"


def count_terms(paths: list[Path]) -> Counter[tuple[str, str]]:
    """Uses per (iri, role) over all inputs."""
    uses: Counter[tuple[str, str]] = Counter()
    for path in paths:
        uses.update(read_terms(path))
    return uses


def declared_terms(paths: list[Path]) -> dict[str, set[str]]:
    """For each vocab file name, the IRIs it gives an rdf:type."""
    from rdflib import Graph, URIRef
    from rdflib.namespace import RDF
    from rdflib.plugins.parsers.notation3 import BadSyntax

    declared: dict[str, set[str]] = {}
    for path in paths:
        graph = Graph()
        try:
            graph.parse(path, format="turtle")
        except (BadSyntax, ValueError) as exc:
            die(f"cannot parse {path} as Turtle: {exc}")
        declared[path.name] = {str(s) for s in graph.subjects(RDF.type, None) if isinstance(s, URIRef)}
    return declared


def build_rows(uses: Counter[tuple[str, str]], declared: dict[str, set[str]]) -> list[dict[str, str]]:
    """CSV rows sorted by namespace, role and term."""
    rows = []
    for (iri, role), n in uses.items():
        namespace, term = split_iri(iri)
        files = sorted(name for name, iris in declared.items() if iri in iris)
        rows.append({"namespace": namespace, "term": term, "role": role, "uses": str(n),
                     "defined_in": ";".join(files)})
    return sorted(rows, key=lambda r: (r["namespace"], r["role"], r["term"]))


def write_rows(path: Path, rows: list[dict[str, str]]) -> None:
    """Write the CSV through a .tmp file in the same folder."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def preflight(args: argparse.Namespace) -> None:
    """Fail before reading anything if a file is missing or the output would be overwritten."""
    for path in [*args.input, *args.vocab]:
        if not path.is_file():
            die(f"file not found: {path}")
    if args.out.exists() and not args.force and not args.dry_run:
        die(f"{args.out} exists (use --force to overwrite)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--input", type=Path, action="append", required=True)
    parser.add_argument("--vocab", type=Path, action="append", default=[])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    preflight(args)

    rows = build_rows(count_terms(args.input), declared_terms(args.vocab))
    for row in rows:
        print(",".join(row[f] for f in FIELDS))
    if args.dry_run:
        print("dry run: nothing written")
        return 0
    write_rows(args.out, rows)
    print(f"wrote {len(rows)} rows to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
