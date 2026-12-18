"""Tests for prov_line_profile.py: parts by subject and predicate, duplicate and distinct counts, CSV output."""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import prov_line_profile as plp

from transform.emitters import emit_prov_triples
from transform.loaders import default_schema_tokens

TOKENS = default_schema_tokens()
RECORD = {
    "properties": {"item-id": "X", "dataset-id": "ds1", "mapping-version": "v1", "revision-id": "r1",
                   "ingest-date": "2026-01-01T00:00:00"},
    "provider-info": {"provider-ddb-id": "P1", "provider-name": "Prov"},
    "source": {"description": {"record": {"href": "/items/X/source/record", "ref": "X",
                                          "type": "http://www.lido-schema.org/"}}},
    "binaries": {"binary": [{"ref": "a", "name": "n", "kind": "http://lic/1"},
                            {"ref": "b", "name": "n", "kind": "http://lic/1"}]},
}


def emit(record: dict[str, Any], cho: str, graph: str, emitted: dict[str, str]) -> list[str]:
    return emit_prov_triples(record, cho, graph, emitted, tokens=TOKENS)


def write_jsonl(tmp_path: Path, records: list[object]) -> Path:
    path = tmp_path / "r.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    return path


def run(tmp_path: Path, records: list[object]) -> tuple[int, int, int, Counter[str], Counter[str]]:
    return plp.profile(write_jsonl(tmp_path, records), None, emit)


def test_parts_by_subject_and_predicate(tmp_path: Path) -> None:
    _r, _d, _t, lines, _distinct = run(tmp_path, [RECORD])
    assert lines["cho"] == 3                        # wasDerivedFrom, isPartOf edm-set, generatedAtTime
    assert lines["source_record"] == 3              # type, isPartOf, conformsTo
    assert lines["graph_level"] == 2 and lines["edm_set"] == 4
    assert lines["binaries:identifier"] == 2 and lines["binaries:title"] == 1
    assert lines["shared:versionInfo"] == 1         # the XSLT node


def test_shared_lines_written_once_and_binaries_repeat_across_records(tmp_path: Path) -> None:
    records, _d, _t, lines, distinct = run(tmp_path, [RECORD, RECORD])
    first = run(tmp_path, [RECORD])[3]
    assert records == 2
    for part in ("shared", "source_record", "edm_set", "graph_level"):
        assert lines[part] == first[part]           # the second record adds none
    assert lines["binaries"] == 2 * first["binaries"]
    assert distinct["binaries"] == first["binaries"]


def test_within_record_duplicates_are_gone(tmp_path: Path) -> None:
    _r, duplicates, _t, _l, _d = run(tmp_path, [RECORD])
    assert duplicates == 0                          # same title and rights for both binaries: written once


def test_part_of_classifies_graph_level_and_ddb_agent() -> None:
    assert plp.part_of("<https://gemea.ise.fiz-karlsruhe.de/graph/ddbedm>", "<p>") == "graph_level"
    assert plp.part_of("<http://www.deutsche-digitale-bibliothek.de>", "<p>") == "shared"
    assert plp.part_of("<https://api.deutsche-digitale-bibliothek.de/2/items/X/source/record>",
                       "<http://purl.org/dc/terms/rights>") == "binaries"


def test_broken_line_is_skipped_and_csv_written(tmp_path: Path) -> None:
    path = tmp_path / "r.jsonl"
    path.write_text("{broken\n" + json.dumps(RECORD) + "\n", encoding="utf-8")
    out = tmp_path / "out.csv"
    assert plp.main([str(path), "--out", str(out)]) == 0
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert {"kind": "summary", "key": "records", "lines": "1", "distinct_lines": "", "per_record": ""} in rows
    assert any(r["kind"] == "part_predicate" and r["key"] == "cho:generatedAtTime" for r in rows)


def test_unknown_source_type_exits(tmp_path: Path) -> None:
    bad = json.loads(json.dumps(RECORD))
    bad["source"]["description"]["record"]["type"] = "http://example.org/x"
    with pytest.raises(SystemExit, match="example.org/x"):
        plp.main([str(write_jsonl(tmp_path, [bad])), "--out", str(tmp_path / "o.csv")])
