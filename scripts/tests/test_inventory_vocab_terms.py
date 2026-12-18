# Purpose:      Tests for scripts/py/inventory_vocab_terms.py, on small N-Quads and Turtle files in tmp_path.
# Usage:        .venv/bin/python -m pytest scripts/tests/test_inventory_vocab_terms.py -q
# Dependencies: pytest, rdflib

from __future__ import annotations

import csv
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py"))
import inventory_vocab_terms as ivt

G = "<https://example.org/graph/prov>"
TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
MLS = "http://www.w3.org/ns/mls#"
PROV = "http://www.w3.org/ns/prov#"

QUADS = [
    f"<urn:x:run> {TYPE} <{MLS}Run> {G} .",
    f"<urn:x:run> {TYPE} <urn:x:local-class> {G} .",
    f'<urn:x:ev> <{MLS}hasValue> "0.94"^^<http://www.w3.org/2001/XMLSchema#decimal> {G} .',
    f"<urn:x:ev> <{PROV}wasGeneratedBy> <urn:x:run> {G} .",
    f'_:b0 <{MLS}hasValue> "1 ä" {G} .',
]
VOCAB = f"""@prefix owl: <http://www.w3.org/2002/07/owl#> .
<{MLS}Run> a owl:Class .
<{MLS}hasValue> a owl:DatatypeProperty .
"""


def write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def run(monkeypatch, *argv: str) -> int:
    monkeypatch.setattr(sys, "argv", ["inventory_vocab_terms.py", *argv])
    return ivt.main()


def rows_by_term(path: Path) -> dict[tuple[str, str], dict[str, str]]:
    with path.open(encoding="utf-8") as handle:
        return {(r["term"], r["role"]): r for r in csv.DictReader(handle)}


def test_main_counts_terms_and_finds_definitions(tmp_path, monkeypatch):
    nq = write(tmp_path / "prov run.nq", "\n".join(QUADS) + "\n")
    vocab = write(tmp_path / "MLSchema.ttl", VOCAB)
    out = tmp_path / "out.csv"

    assert run(monkeypatch, "--input", str(nq), "--vocab", str(vocab), "--out", str(out)) == 0

    rows = rows_by_term(out)
    assert rows[("hasValue", "property")]["uses"] == "2"
    assert rows[("hasValue", "property")]["defined_in"] == "MLSchema.ttl"
    assert rows[("Run", "class")]["namespace"] == MLS
    assert rows[("wasGeneratedBy", "property")]["defined_in"] == ""
    assert rows[("type", "property")]["uses"] == "2"
    assert ("local-class", "class") not in rows


@pytest.mark.parametrize("iri, expected", [
    (f"{MLS}Run", (MLS, "Run")),
    ("https://prov-cred.org/ns/MicroF1", ("https://prov-cred.org/ns/", "MicroF1")),
    ("http://rdaregistry.info/Elements/c/C10001", ("http://rdaregistry.info/Elements/c/", "C10001")),
])
def test_split_iri_cuts_at_last_hash_or_slash(iri, expected):
    assert ivt.split_iri(iri) == expected


def test_count_terms_empty_input_gives_nothing(tmp_path):
    nq = write(tmp_path / "empty.nq", "\n")

    assert not ivt.count_terms([nq])


def test_main_malformed_line_exits_1(tmp_path, monkeypatch, capsys):
    nq = write(tmp_path / "bad.nq", "@prefix prov: <http://www.w3.org/ns/prov#> .\n")

    with pytest.raises(SystemExit) as exc:
        run(monkeypatch, "--input", str(nq), "--out", str(tmp_path / "o.csv"))

    assert exc.value.code == 1
    assert "not an N-Quads line" in capsys.readouterr().err


def test_main_bad_vocab_exits_1(tmp_path, monkeypatch, capsys):
    nq = write(tmp_path / "in.nq", QUADS[0] + "\n")
    vocab = write(tmp_path / "bad.ttl", "this is not turtle")

    with pytest.raises(SystemExit) as exc:
        run(monkeypatch, "--input", str(nq), "--vocab", str(vocab), "--out", str(tmp_path / "o.csv"))

    assert exc.value.code == 1
    assert "cannot parse" in capsys.readouterr().err


def test_main_missing_input_exits_1(tmp_path, monkeypatch, capsys):
    with pytest.raises(SystemExit) as exc:
        run(monkeypatch, "--input", str(tmp_path / "nope.nq"), "--out", str(tmp_path / "o.csv"))

    assert exc.value.code == 1
    assert "not found" in capsys.readouterr().err


def test_main_unknown_flag_exits_2(monkeypatch):
    with pytest.raises(SystemExit) as exc:
        run(monkeypatch, "--bogus")

    assert exc.value.code == 2


def test_main_refuses_overwrite_without_force(tmp_path, monkeypatch):
    nq = write(tmp_path / "in.nq", QUADS[0] + "\n")
    out = write(tmp_path / "out.csv", "keep")

    with pytest.raises(SystemExit) as exc:
        run(monkeypatch, "--input", str(nq), "--out", str(out))

    assert exc.value.code == 1
    assert out.read_text(encoding="utf-8") == "keep"


def test_main_dry_run_writes_nothing(tmp_path, monkeypatch):
    nq = write(tmp_path / "in.nq", QUADS[0] + "\n")
    out = tmp_path / "out.csv"

    assert run(monkeypatch, "--input", str(nq), "--out", str(out), "--dry-run") == 0

    assert not out.exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_main_force_rerun_is_identical(tmp_path, monkeypatch):
    nq = write(tmp_path / "in.nq", "\n".join(QUADS) + "\n")
    out = tmp_path / "out.csv"
    run(monkeypatch, "--input", str(nq), "--out", str(out))
    first = out.read_text(encoding="utf-8")

    run(monkeypatch, "--input", str(nq), "--out", str(out), "--force")

    assert out.read_text(encoding="utf-8") == first
