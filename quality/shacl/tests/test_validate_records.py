"""Unit tests for validate_records.py (pure functions; no transform, no full run)."""

import argparse
import gzip
import json
import sys
from pathlib import Path

import pytest
from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import RDF, SH

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import validate_records as vr  # noqa: E402

SHAPES = Path(__file__).resolve().parents[1] / "ddb-quality-shapes.shacl.ttl"
G = "<https://gemea.ise.fiz-karlsruhe.de/graph/ddbedm>"


# ─── absolutize_line ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("line, expected", [
    (f"<http://a/s> <http://a/p> <#/currentLocation/> {G} .",
     f"<http://a/s> <http://a/p> <urn:ddbedm-unresolved:#/currentLocation/> {G} ."),
    (f"<http://a/s> <http://a/p> <event/creation> {G} .",
     f"<http://a/s> <http://a/p> <urn:ddbedm-unresolved:event/creation> {G} ."),
    (f"<urn:ddbedm:X> <http://a/p> <http://d-nb.info/gnd/1> {G} .",
     f"<urn:ddbedm:X> <http://a/p> <http://d-nb.info/gnd/1> {G} ."),
])
def test_absolutize_line_prefixes_only_relative_iris(line, expected):
    assert vr.absolutize_line(line) == expected


def test_absolutize_line_leaves_literal_with_brackets_and_quotes():
    line = f'<http://a/s> <http://a/p> "see <x> and \\"q\\""@de {G} .'

    assert vr.absolutize_line(line) == line


def test_absolutize_line_keeps_datatype_iri():
    line = f'<http://a/s> <http://a/p> "1"^^<http://www.w3.org/2001/XMLSchema#integer> {G} .'

    assert vr.absolutize_line(line) == line


def test_quads_to_graph_reads_relative_iri_as_one_term():
    lines = [f"<http://a/s> <http://a/p> <#/currentLocation/> {G} ."]

    graph = vr.quads_to_graph(lines)

    assert set(graph) == {(URIRef("http://a/s"), URIRef("http://a/p"),
                           URIRef("urn:ddbedm-unresolved:#/currentLocation/"))}


def test_quads_to_graph_empty_input_gives_empty_graph():
    assert len(vr.quads_to_graph([])) == 0


# ─── shapes ──────────────────────────────────────────────────────────────────

def test_shape_rows_maps_property_shapes_to_their_row():
    shapes = Graph().parse(SHAPES)

    rows = vr.shape_rows(shapes)

    node = URIRef("http://gemea.ise.fiz-karlsruhe.de/quality/shapes#CORTEX-05")
    if node not in rows:  # namespace as declared in the file
        node = next(s for s, r in rows.items() if r == "CORTEX-05" and isinstance(s, URIRef))
    for prop_shape in shapes.objects(node, SH.property):
        assert rows[prop_shape] == "CORTEX-05"


def test_row_targets_marks_deactivated_rows():
    targets = vr.row_targets(Graph().parse(SHAPES))

    assert targets["CORTEX-21"]["active"] is False
    assert targets["CORTEX-25"]["active"] is True


def test_targeted_rows_finds_class_target_only_when_instance_present():
    targets = {"R1": {"class": {URIRef("http://x/C")}, "node": set(), "subjects_of": set(),
                      "objects_of": set(), "active": True}}
    data = Graph()

    assert vr.targeted_rows(data, targets) == set()
    data.add((URIRef("http://x/i"), RDF.type, URIRef("http://x/C")))
    assert vr.targeted_rows(data, targets) == {"R1"}


# ─── result_lines ────────────────────────────────────────────────────────────

def make_report(shape):
    report = Graph()
    rep, res = BNode(), BNode()
    report.add((rep, RDF.type, SH.ValidationReport))
    report.add((rep, SH.conforms, Literal(False)))
    report.add((rep, SH.result, res))
    report.add((res, RDF.type, SH.ValidationResult))
    report.add((res, SH.sourceShape, shape))
    report.add((res, SH.resultSeverity, SH.Warning))
    report.add((res, SH.focusNode, URIRef("urn:ddbedm:X")))
    return report


def test_result_lines_links_result_to_shared_report_with_row_and_record():
    shape = URIRef("http://x/shape")

    lines, counts = vr.result_lines(make_report(shape), {shape: "CORTEX-25"}, "ABC", "s0l0")

    text = "\n".join(lines)
    assert counts == {("CORTEX-25", "Warning"): 1}
    assert "_:report <http://www.w3.org/ns/shacl#result> _:s0l0b0 ." in text
    assert '_:s0l0b0 <http://purl.org/dc/terms/identifier> "CORTEX-25" .' in text
    assert "<http://www.deutsche-digitale-bibliothek.de/item/ABC>" in text
    assert "ValidationReport" not in text  # the merge writes the one report head


def test_result_lines_unknown_shape_counts_as_unknown():
    lines, counts = vr.result_lines(make_report(URIRef("http://x/other")), {}, "ABC", "p")

    assert counts == {("UNKNOWN", "Warning"): 1}


# ─── index, parts, CLI ───────────────────────────────────────────────────────

def test_build_index_offsets_point_at_shard_starts(tmp_path):
    src = tmp_path / "in.jsonl"
    src.write_bytes(b"".join(f'{{"n": {i}}}\n'.encode() for i in range(5)))

    shards = vr.build_index(src, shard_size=2, limit=None)

    assert [s["count"] for s in shards] == [2, 2, 1]
    with open(src, "rb") as fh:
        fh.seek(shards[2]["offset"])
        assert json.loads(fh.readline()) == {"n": 4}


def test_build_index_limit_stops_early(tmp_path):
    src = tmp_path / "in.jsonl"
    src.write_text("{}\n" * 10)

    assert sum(s["count"] for s in vr.build_index(src, 3, limit=4)) == 4


@pytest.mark.parametrize("text, expected", [("1/1", (1, 1)), ("3/4", (3, 4))])
def test_parse_part_accepts_i_of_n(text, expected):
    assert vr.parse_part(text) == expected


@pytest.mark.parametrize("text", ["0/4", "5/4", "x", "1-4"])
def test_parse_part_rejects_bad_values(text):
    with pytest.raises(argparse.ArgumentTypeError):
        vr.parse_part(text)


def test_merge_refuses_when_shards_missing(tmp_path):
    (tmp_path / "shards.json").write_text(json.dumps(
        {"meta": {"graphs": ["ddbedm"], "shapes": str(SHAPES)},
         "shards": [{"shard": 0, "offset": 0, "count": 1}]}))

    with pytest.raises(SystemExit) as exc:
        vr.merge(tmp_path, "c", "s")
    assert exc.value.code == 1


def test_merge_concatenates_parts_into_one_report(tmp_path):
    (tmp_path / "parts" / "ddbedm").mkdir(parents=True)
    (tmp_path / "shards.json").write_text(json.dumps(
        {"meta": {"graphs": ["ddbedm"], "shapes": str(SHAPES)},
         "shards": [{"shard": 0, "offset": 0, "count": 1}, {"shard": 1, "offset": 0, "count": 1}]}))
    for shard in (0, 1):
        paths = vr.shard_paths(tmp_path, shard)
        with gzip.open(paths["ddbedm"], "wt") as fh:
            fh.write(f"_:report <http://www.w3.org/ns/shacl#result> _:s{shard} .\n"
                     f"_:s{shard} <{RDF.type}> <{SH.ValidationResult}> .\n")
        paths["stats"].write_text(json.dumps(
            {"records": 1, "failed": [], "graphs": {"ddbedm": {
                "counts": {"CORTEX-25|Warning": 1}, "targeted": {"CORTEX-25": 1},
                "records_hit": {"CORTEX-25": 1}}}}))

    assert vr.merge(tmp_path, "bd4b265", "abc") == 0

    report = Graph().parse(data=gzip.open(tmp_path / "shacl-report-ddbedm.ttl.gz", "rt").read(),
                           format="turtle")
    heads = list(report.subjects(RDF.type, SH.ValidationReport))
    assert len(heads) == 1
    assert len(list(report.objects(heads[0], SH.result))) == 2
    summary = (tmp_path / "shacl-summary-ddbedm.csv").read_text().splitlines()
    row = next(ln for ln in summary if ln.startswith("CORTEX-25,"))
    assert row.split(",")[2:7] == ["checked", "2", "2", "2", "2"]
