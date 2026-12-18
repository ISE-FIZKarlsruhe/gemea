"""Tests for nq_graph_class_counts.py."""
from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nq_graph_class_counts import count, main

T = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
G = "<https://example.org/graph/{}>"


def write(tmp_path: Path, lines: list[str]) -> Path:
    path = tmp_path / "in.nq"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_counts_lines_per_graph_and_types(tmp_path: Path) -> None:
    path = write(tmp_path, [
        f"<urn:a> {T} <urn:C> {G.format('mocho')} .",
        f"<urn:a> {T} <urn:C> {G.format('mocho')} .",
        f"<urn:b> {T} <urn:C> {G.format('mocho')} .",
        f'<urn:a> <urn:p> "x y . z"@de {G.format("ddbedm")} .',
    ])
    graphs, type_lines, subjects, bad = count(path)
    assert graphs == {"mocho": 3, "ddbedm": 1}
    assert type_lines[("mocho", "urn:C")] == 3
    assert subjects[("mocho", "urn:C")] == 2
    assert bad == 0


def test_line_without_graph_counts_as_bad(tmp_path: Path) -> None:
    path = write(tmp_path, ['<urn:a> <urn:p> "x" .', ""])
    graphs, _, _, bad = count(path)
    assert not graphs
    assert bad == 1


def test_main_writes_csv(tmp_path: Path) -> None:
    path = write(tmp_path, [f"<urn:a> {T} <urn:C> {G.format('prov')} ."])
    out = tmp_path / "out.csv"
    assert main([str(path), "--out", str(out)]) == 0
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert rows[0] == {"kind": "graph", "graph": "prov", "key": "", "lines": "1", "distinct_subjects": ""}
    assert rows[1]["key"] == "urn:C"


def test_missing_input_exits(tmp_path: Path) -> None:
    try:
        main([str(tmp_path / "nope.nq")])
    except SystemExit as exc:
        assert "not found" in str(exc)
    else:
        raise AssertionError("expected SystemExit")
