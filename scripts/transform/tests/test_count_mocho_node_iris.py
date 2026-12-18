"""Tests for tools/count_mocho_node_iris.py (draft 18 oracle counts)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import count_mocho_node_iris as cm

M = "<https://gemea.ise.fiz-karlsruhe.de/graph/mocho>"
D = "<https://gemea.ise.fiz-karlsruhe.de/graph/ddbedm>"
CHO = "<https://gemea.ise.fiz-karlsruhe.de/mocho/AAAA>"
LABEL = "<http://www.w3.org/2000/01/rdf-schema#label>"
SUBJECT = "<http://purl.org/dc/terms/subject>"
SOURCE = "<http://purl.org/dc/terms/source>"
PARTOF = "<http://purl.org/dc/terms/isPartOf>"
PT_ID = "Z22RFO5M645SDLVTS3Q6RJADEP6QYBEJ"


def quad(s: str, p: str, o: str, g: str) -> str:
    return f"{s} {p} {o} {g} .\n"


def test_count_quads_urn_and_relative_terms_in_mocho_counted_per_predicate():
    lines = [
        quad(CHO, SUBJECT, "<urn:ddbedm:C1>", M),
        quad("<urn:ddbedm:C1>", LABEL, '"Faust drama"@de', M),
        quad(CHO, SOURCE, "<YMNQO73H64XGDEZZUNM4S6QIXXUVSUCZ>", M),
    ]

    counts = cm.count_quads(lines)

    assert counts[("urn_object", SUBJECT)] == 1
    assert counts[("urn_subject", LABEL)] == 1
    assert counts[("relative_object", SOURCE)] == 1


def test_count_quads_ddbedm_lines_not_counted_as_mocho():
    counts = cm.count_quads([quad("<urn:ddbedm:C1>", LABEL, '"x"', D)])

    assert sum(counts.values()) == 0


def test_count_quads_minted_iris_counted_by_class_segment():
    lines = [
        quad(CHO, SUBJECT, "<https://gemea.ise.fiz-karlsruhe.de/mocho/concept/C1>", M),
        quad("<https://gemea.ise.fiz-karlsruhe.de/mocho/concept/C1>", LABEL, '"x"', M),
    ]

    counts = cm.count_quads(lines)

    assert counts[("minted_object", "concept")] == 1
    assert counts[("minted_subject", "concept")] == 1
    assert ("minted_subject", "AAAA") not in counts   # the CHO IRI is not a minted node


def test_count_quads_partof_item_that_is_a_physicalthing_id_counted():
    lines = [
        quad(f"<urn:ddbedm:{PT_ID}>", cm.RDF_TYPE, cm.EDM_PHYSICAL_THING, D),
        quad(CHO, PARTOF, f"<{cm.DDB_ITEM}{PT_ID}>", M),
        quad(CHO, PARTOF, f"<{cm.DDB_ITEM}QR4IVRTGIVYDTHDHZLPNDTZYP2CIKOBL>", M),
    ]

    counts = cm.count_quads(lines)

    assert counts[("partof_item", PARTOF)] == 2
    assert counts[("partof_item_physicalthing", PARTOF)] == 1


def test_split_quad_literal_with_blanks_keeps_object_whole():
    _s, _p, o, g = cm.split_quad(quad(CHO, LABEL, '"Faust , eine Tragödie"@de', M))

    assert o == '"Faust , eine Tragödie"@de'
    assert g == M


@pytest.mark.parametrize("line", ["\n", "# comment\n", "broken line\n"])
def test_split_quad_blank_comment_or_unterminated_line_gives_none(line):
    assert cm.split_quad(line) is None


def test_main_existing_out_without_force_exits_1(tmp_path, monkeypatch, capsys):
    nq = tmp_path / "items with space.nq"
    nq.write_text(quad(CHO, SUBJECT, "<urn:ddbedm:C1>", M), encoding="utf-8")
    out = tmp_path / "out.csv"
    out.write_text("old")
    monkeypatch.setattr(sys, "argv", ["x", str(nq), "--out", str(out)])

    with pytest.raises(SystemExit) as exc:
        cm.main()

    assert exc.value.code == 1
    assert "--force" in capsys.readouterr().err
    assert out.read_text() == "old"


def test_main_writes_csv_and_no_tmp_left(tmp_path, monkeypatch):
    nq = tmp_path / "items.nq"
    nq.write_text(quad(CHO, SUBJECT, "<urn:ddbedm:C1>", M), encoding="utf-8")
    out = tmp_path / "out.csv"
    monkeypatch.setattr(sys, "argv", ["x", str(nq), "--out", str(out)])

    assert cm.main() == 0

    assert out.read_text().splitlines() == [
        "measure,predicate,triples", "urn_object,http://purl.org/dc/terms/subject,1"]
    assert not list(tmp_path.glob("*.tmp"))


def test_main_missing_input_exits_1(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["x", str(tmp_path / "none.nq"), "--out", str(tmp_path / "o.csv")])

    with pytest.raises(SystemExit) as exc:
        cm.main()

    assert exc.value.code == 1
