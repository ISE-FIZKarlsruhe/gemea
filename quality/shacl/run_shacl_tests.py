"""run_shacl_tests: check the DDB quality shapes against their fixtures.

Usage:   python run_shacl_tests.py [--shapes PATH] [--fixtures DIR]
Inputs:  ddb-quality-shapes.shacl.ttl and fixtures/*.ttl next to this script.
Outputs: one line per fixture on stdout; exit 0 = all tested fixtures as
         expected, 1 = a mismatch or a metadata error, 2 = usage error.
Deps:    rdflib >= 7; pyshacl optional (requirements-quality.txt).
Assumes: with pyshacl, every shape runs. Without it, only the shapes with
         sh:sparql run (their SELECT executed by rdflib with $this bound to
         each sh:targetClass instance); SHACL Core shapes are parse-only.
         The harness is kept next to the shapes, not under scripts/.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rdflib import Graph, URIRef
from rdflib.namespace import DCTERMS, RDF, RDFS, SH

HERE = Path(__file__).resolve().parent
DDB = "http://www.deutsche-digitale-bibliothek.de/item/"

# fixture file -> (defect_id, focus nodes that must be reported; all others must not)
EXPECTED: dict[str, tuple[str, set[str]]] = {
    "cortex-05.ttl": ("CORTEX-05", {DDB + "2226DOU65XGEDUS7HVSHCBZ5KGF7QIG3",
                                    "urn:ddbedm:FIXTURE05EVENT", "urn:ddbedm:FIXTURE05AGG"}),
    "cortex-18.ttl": ("CORTEX-18", {"urn:ddbedm:FIXTURE18EVENT"}),
    "cortex-21.ttl": ("CORTEX-21", set()),  # deactivated stub: never reports
    "cortex-25.ttl": ("CORTEX-25", {"urn:ddbedm:PDGYVKM2ILW5475GDPUDW5ABOMPOTJNR",
                                    "urn:ddbedm:/timeBeginEnd",
                                    "urn:ddbedm:KSWCWFQHAOH6LYB64RG22HO3QV3XU2PT"}),
    "ddbedm-06.ttl": ("DDBEDM-06", {DDB + "23KUA5NVHEDNAAG277H7UQJ4NTADQ5SN"}),
    "ddbedm-10.ttl": ("DDBEDM-10", {"urn:ddbedm:FIXTURE10EVENTA"}),
    "ddbedm-15.ttl": ("DDBEDM-15", {"urn:ddbedm:FIXTURE15AGENTA"}),
    # rows added 2026-12-11; a *-bad.ttl / *-part.ttl file holds a violating record
    # alone where the shape's query scans the whole record graph
    "cortex-01.ttl": ("CORTEX-01", {"urn:ddbedm:FIXTURE01EVENTBAD"}),
    "cortex-03.ttl": ("CORTEX-03", {DDB + "FIXTURE03CHOBAD"}),
    "cortex-07.ttl": ("CORTEX-07", {"http://d-nb.info/gnd/"}),
    "cortex-08.ttl": ("CORTEX-08", set()),
    "cortex-08-bad.ttl": ("CORTEX-08", {DDB + "F3VJO6QILRI2YQ3WMZQBM6HXIIXERDQE"}),
    "cortex-08-fixed.ttl": ("CORTEX-08", set()),  # after the CORTEX-08 fix (2026-12-12)
    "cortex-09.ttl": ("CORTEX-09", {DDB + "FIXTURE09CHOBAD"}),
    "cortex-11.ttl": ("CORTEX-11", {DDB + "2223NQMWC7DNLEZC64FABTLPU7AQJ7IW"}),
    "cortex-12.ttl": ("CORTEX-12", set()),
    "cortex-12-bad.ttl": ("CORTEX-12", {DDB + "FIXTURE12CHOBAD"}),
    "cortex-13.ttl": ("CORTEX-13", {"urn:ddbedm:FIXTURE13AGENTBAD"}),
    "cortex-20.ttl": ("CORTEX-20", {DDB + "P5QFMJZ33ZZ2NSSRBAH2LJOCHXRN6PCW"}),
    "cortex-22.ttl": ("CORTEX-22", set()),
    "cortex-22-bad.ttl": ("CORTEX-22", {DDB + "4VTG3ZUJA47JC4BPK6BFIV24FCBI27H6"}),
    "cortex-22-part.ttl": ("CORTEX-22", {DDB + "FIXTURE22CHOPART"}),
    "cortex-24.ttl": ("CORTEX-24", set()),  # deactivated stub: never reports
    "ddbedm-02.ttl": ("DDBEDM-02", {"urn:ddbedm:FIXTURE02AGENTBAD", "urn:ddbedm:FIXTURE02EVENTBAD"}),
    "ddbedm-04.ttl": ("DDBEDM-04", {"urn:ddbedm:FIXTURE04AGENTBAD"}),
    "ddbedm-14.ttl": ("DDBEDM-14", {DDB + "FIXTURE14CHOAGENT", DDB + "RVCQRS73KQAJQAJ2AQY62LS6BFGYUYXJ"}),
    "ddbedm-16.ttl": ("DDBEDM-16", {DDB + "243AAF5LBQ34A3FYZB23ZKVT3N5RKSCO"}),
    "ddbedm-17.ttl": ("DDBEDM-17", {"urn:ddbedm:FIXTURE17EVENTBAD"}),
    "ddbedm-19.ttl": ("DDBEDM-19", {DDB + "PBTQSCHNMVI5TV25H4AEWCXCTBEMIFXP"}),
    "ddbedm-23.ttl": ("DDBEDM-23", {"urn:ddbedm:FIXTURE23EVENTBAD"}),
    # verifier cases, 2026-12-11
    "ddbedm-14-names.ttl": ("DDBEDM-14", set()),
    "cortex-22-quarter.ttl": ("CORTEX-22", {DDB + "FIXTURE22QUARTER"}),
    "cortex-22-third.ttl": ("CORTEX-22", {DDB + "FIXTURE22THIRD"}),
    "cortex-07-more.ttl": ("CORTEX-07", {"http://d-nb.info/gnd/", "https://d-nb.info/gnd"}),
    "ddbedm-16-org.ttl": ("DDBEDM-16", set()),
}


def row_shapes(shapes: Graph) -> dict[str, list[URIRef]]:
    """Map defect_id -> node shape IRIs (shapes annotated with dcterms:identifier).

    A row may have several node shapes, e.g. one per severity (DDBEDM-14).
    """
    ids: dict[str, list[URIRef]] = {}
    for shape, o in shapes.subject_objects(DCTERMS.identifier):
        ids.setdefault(str(o), []).append(shape)
    return ids


def declared_severity(shapes: Graph, shape: URIRef) -> URIRef:
    """Severity SHACL applies for a shape: its own sh:severity, else sh:Violation."""
    return shapes.value(shape, SH.severity) or SH.Violation


def metadata_errors(shapes: Graph, ids: dict[str, list[URIRef]]) -> list[str]:
    """List missing label, comment, message or severity per row shape.

    sh:severity on an sh:SPARQLConstraint node is an error: SHACL ignores it
    and takes the severity from the shape (DDBEDM-14 reported Violation for
    its warning and info constraints before 2026-12-11).
    """
    errors = []
    for defect_id, row in ids.items():
        for shape in row:
            label = str(shapes.value(shape, RDFS.label) or "")
            if not label.startswith(defect_id + " "):
                errors.append(f"{defect_id}: rdfs:label must start with the ID")
            if "Stage" not in str(shapes.value(shape, RDFS.comment) or ""):
                errors.append(f"{defect_id}: rdfs:comment must name the stage")
            props = list(shapes.objects(shape, SH.property))
            sparql = list(shapes.objects(shape, SH.sparql))
            if not any(shapes.value(p, SH.message) for p in [shape, *props, *sparql]):
                errors.append(f"{defect_id}: no sh:message")
            if not any(shapes.value(p, SH.severity) for p in [shape, *props]):
                errors.append(f"{defect_id}: no sh:severity on the shape or a property shape")
            if any(shapes.value(c, SH.severity) for c in sparql):
                errors.append(f"{defect_id}: sh:severity on an sh:SPARQLConstraint is ignored; put it on the shape")
    return errors


def owning_shape(shapes: Graph, source: URIRef, ids: dict[str, list[URIRef]]) -> tuple[str, URIRef] | None:
    """(defect ID, row shape) for a result's source shape: the shape itself or its sh:property parent."""
    by_shape = {shape: defect_id for defect_id, row in ids.items() for shape in row}
    for candidate in (source, shapes.value(None, SH.property, source)):
        if candidate in by_shape:
            return by_shape[candidate], candidate
    return None


def focus_with_pyshacl(data: Graph, shapes: Graph, ids: dict[str, list[URIRef]], defect_id: str) -> tuple[set[str], list[str]]:
    """Focus nodes that pyshacl reports for one row, and severity mismatches.

    A mismatch is a result whose sh:resultSeverity differs from the severity
    declared on its source shape (property shape, else the row shape).
    """
    from pyshacl import validate

    _, report, _ = validate(data, shacl_graph=shapes, advanced=True)
    found, mismatches = set(), []
    for result in report.subjects(RDF.type, SH.ValidationResult):
        source = report.value(result, SH.sourceShape)
        owner = owning_shape(shapes, source, ids)
        if owner is None or owner[0] != defect_id:
            continue
        found.add(str(report.value(result, SH.focusNode)))
        expected = shapes.value(source, SH.severity) or declared_severity(shapes, owner[1])
        reported = report.value(result, SH.resultSeverity)
        if reported != expected:
            mismatches.append(f"{defect_id}: reported {reported}, declared {expected}")
    return found, mismatches


def focus_with_rdflib(data: Graph, shapes: Graph, shape: URIRef) -> set[str] | None:
    """Focus nodes from the shape's sh:sparql SELECT run by rdflib; None if no sh:sparql."""
    constraint = shapes.value(shape, SH.sparql)
    if constraint is None or shapes.value(shape, SH.deactivated):
        return None
    prefix_node = shapes.value(constraint, SH.prefixes)
    prologue = "".join(
        f"PREFIX {shapes.value(d, SH.prefix)}: <{shapes.value(d, SH.namespace)}>\n"
        for d in shapes.objects(prefix_node, SH.declare))
    query = prologue + str(shapes.value(constraint, SH.select))
    found = set()
    for target_class in shapes.objects(shape, SH.targetClass):
        for node in data.subjects(RDF.type, target_class):
            if list(data.query(query, initBindings={"this": node})):
                found.add(str(node))
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--shapes", type=Path, default=HERE / "ddb-quality-shapes.shacl.ttl")
    parser.add_argument("--fixtures", type=Path, default=HERE / "fixtures")
    args = parser.parse_args()
    if not args.shapes.is_file() or not args.fixtures.is_dir():
        print(f"ERROR: {args.shapes} or {args.fixtures} missing", file=sys.stderr)
        return 2

    shapes = Graph().parse(args.shapes)
    ids = row_shapes(shapes)
    print(f"shapes: {len(shapes)} triples, rows {sorted(ids)}")
    failures = metadata_errors(shapes, ids)
    for error in failures:
        print("METADATA", error)

    try:
        import pyshacl  # noqa: F401
        engine = "pyshacl"
    except ImportError:
        engine = "rdflib (sh:sparql only)"
    print(f"engine: {engine}")

    for name, (defect_id, expected) in EXPECTED.items():
        data = Graph().parse(args.fixtures / name)
        mismatches: list[str] = []
        if engine == "pyshacl":
            found, mismatches = focus_with_pyshacl(data, shapes, ids, defect_id)
        else:
            per_shape = [focus_with_rdflib(data, shapes, shape) for shape in ids[defect_id]]
            ran = [f for f in per_shape if f is not None]
            found = set().union(*ran) if ran else None
        if found is None:
            print(f"PARSE-ONLY {name}: {len(data)} triples parsed; {defect_id} not run")
            continue
        for mismatch in mismatches:
            print("SEVERITY", name, mismatch)
        status = "PASS" if found == expected and not mismatches else "FAIL"
        if status == "FAIL":
            failures.append(name)
        print(f"{status} {name}: reported {sorted(found)}; expected {sorted(expected)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
