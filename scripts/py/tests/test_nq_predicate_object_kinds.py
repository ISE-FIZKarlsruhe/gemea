"""Tests for nq_predicate_object_kinds.py."""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nq_predicate_object_kinds import count, main, object_kind

DC = "http://purl.org/dc/elements/1.1/contributor"
PUB = "http://purl.org/dc/elements/1.1/publisher"
G = "<https://example.org/graph/{}>"


def write(tmp_path: Path, lines: list[str]) -> Path:
    path = tmp_path / "in.nq"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_object_kind_iri_blank_literal() -> None:
    assert object_kind("<urn:x>") == "iri"
    assert object_kind("_:b1") == "blank"
    assert object_kind('"Name"@de') == "literal"


def test_counts_chosen_predicates_per_graph_and_kind(tmp_path: Path) -> None:
    path = write(tmp_path, [
        f"<urn:a> <{DC}> <urn:agent> {G.format('mocho')} .",
        f'<urn:a> <{DC}> "A. Name . x" {G.format("mocho")} .',
        f"<urn:b> <{DC}> <urn:agent> {G.format('ddbedm')} .",
        f"<urn:b> <{PUB}> <urn:org> {G.format('mocho')} .",
        f"<urn:b> <urn:other> <urn:org> {G.format('mocho')} .",
    ])
    counts, bad = count(path, {DC, PUB})
    assert counts == {
        ("mocho", DC, "iri"): 1,
        ("mocho", DC, "literal"): 1,
        ("ddbedm", DC, "iri"): 1,
        ("mocho", PUB, "iri"): 1,
    }
    assert bad == 0


def test_line_without_graph_counts_as_bad(tmp_path: Path) -> None:
    path = write(tmp_path, [f'<urn:a> <{DC}> "x" .', ""])
    counts, bad = count(path, {DC})
    assert not counts
    assert bad == 1


def test_main_writes_csv(tmp_path: Path) -> None:
    path = write(tmp_path, [f"<urn:a> <{DC}> <urn:agent> {G.format('mocho')} ."])
    out = tmp_path / "out.csv"
    assert main([str(path), "--predicate", DC, "--out", str(out)]) == 0
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert rows == [{"graph": "mocho", "predicate": DC, "object_kind": "iri", "lines": "1"}]


def test_main_refuses_to_overwrite_without_force(tmp_path: Path) -> None:
    path = write(tmp_path, [f"<urn:a> <{DC}> <urn:agent> {G.format('mocho')} ."])
    out = tmp_path / "out.csv"
    out.write_text("keep\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        main([str(path), "--predicate", DC, "--out", str(out)])
    assert out.read_text(encoding="utf-8") == "keep\n"
    assert main([str(path), "--predicate", DC, "--out", str(out), "--force"]) == 0


@pytest.mark.parametrize("bad", ["<http://x/p>", "dc:contributor"])
def test_main_rejects_predicate_not_full_iri(tmp_path: Path, bad: str) -> None:
    path = write(tmp_path, [f"<urn:a> <{DC}> <urn:agent> {G.format('mocho')} ."])
    with pytest.raises(SystemExit):
        main([str(path), "--predicate", bad, "--out", str(tmp_path / "o.csv")])


def test_main_missing_input_exits(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        main([str(tmp_path / "nope.nq"), "--predicate", DC, "--out", str(tmp_path / "o.csv")])
