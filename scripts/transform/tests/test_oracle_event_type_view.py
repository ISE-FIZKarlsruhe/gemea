"""Tests for tools/oracle_event_type_view.py (sprint-01 draft 45 oracle)."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from transform.tools import oracle_event_type_view as oracle

G = "https://gemea.ise.fiz-karlsruhe.de/graph/"
CHO = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "A" * 32 + ">"
GND = "<https://d-nb.info/gnd/1>"
DDB_LINE = f"<urn:ddbedm:E> <http://www.europeana.eu/schemas/edm/hasType> <http://x/lido00003> <{G}ddbedm> .\n"
PROV_LINE = f"<urn:a> <http://www.w3.org/ns/prov#wasDerivedFrom> <urn:b> <{G}prov> .\n"
CONTRIB = f"{CHO} <http://purl.org/dc/terms/contributor> {GND} <{G}mocho> .\n"
P30081 = f"{CHO} <http://rdaregistry.info/Elements/m/P30081> {GND} <{G}mocho> .\n"
TS_TYPE = f"_:ts <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <http://www.europeana.eu/schemas/edm/TimeSpan> <{G}mocho> .\n"
TITLE = f'{CHO} <http://purl.org/dc/terms/title> "x" <{G}mocho> .\n'

UNKNOWN_ROWS = [
    ["part", "sector", "sector_label", "records_all_unknown", "view_eq_events", "view_more", "view_fewer", "view_none"],
    ["records", "", "All", "3", "1", "1", "1", "1"],
    ["records", "1", "Archive", "3", "1", "1", "1", "1"],
]
PAIRED_ROWS = [
    ["part", "sector", "sector_label", "paired_records", "values_match_de", "values_no_match",
     "paired_multi_event_multi_value", "concept", "n_values"],
    ["records", "", "All", "1", "1", "0", "0", "", ""],
    ["concepts", "", "All", "", "", "", "", "lido00007", "1"],
]


def _counters(**over: Any) -> dict[str, Any]:
    block: dict[str, Any] = {"records_all_unknown": 3, "records_paired": 1, "pairing_skipped_more": 1,
                             "pairing_skipped_fewer": 1, "pairing_skipped_none": 1, "events_from_view": 1,
                             "events_no_exact_match": 0, "order_risk_records": 0, "by_type": {"lido00007": 1}}
    block.update(over)
    return block


def _dup_record() -> dict[str, Any]:
    """One Event node listed twice, two "Herstellung" values: paired by entries, "more" by distinct nodes."""
    event = {"about": "E" * 32, "hasType": {"resource": "http://terminology.lido-schema.org/lido00003"}}
    field = {"id": "flex_mus_neu_100", "value": [{"content": "Herstellung"}, {"content": "Herstellung"}]}
    return {"edm": {"RDF": {"ProvidedCHO": {"about": "http://www.deutsche-digitale-bibliothek.de/item/" + "D" * 32},
                            "Event": [event, dict(event)]}},
            "view": {"item": {"fields": [{"usage": "display", "field": [field]}]}}}


def _setup(tmp_path: Path, new_lines: list[str], new_block: dict[str, Any],
           new_extra: dict[str, Any] | None = None, records: list[dict[str, Any]] | None = None) -> list[str]:
    base_lines = [DDB_LINE, PROV_LINE, CONTRIB, TITLE]
    (tmp_path / "base.nq").write_text("".join(base_lines), encoding="utf-8")
    (tmp_path / "new.nq").write_text("".join(new_lines), encoding="utf-8")
    base_stats = {"run": {"timestamp": "a"}, "records": {"timespan": {"nodes_written": 0}}}
    new_stats = {"run": {"timestamp": "b"},
                 "records": {"timespan": {"nodes_written": 1}, "event_type_view": new_block}, **(new_extra or {})}
    (tmp_path / "base.json").write_text(json.dumps(base_stats), encoding="utf-8")
    (tmp_path / "new.json").write_text(json.dumps(new_stats), encoding="utf-8")
    (tmp_path / "items.json").write_text("".join(json.dumps(r) + "\n" for r in records or []), encoding="utf-8")
    for name, rows in (("unknown.csv", UNKNOWN_ROWS), ("paired.csv", PAIRED_ROWS)):
        with open(tmp_path / name, "w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerows(rows)
    return ["--base-nq", str(tmp_path / "base.nq"), "--new-nq", str(tmp_path / "new.nq"),
            "--base-stats", str(tmp_path / "base.json"), "--new-stats", str(tmp_path / "new.json"),
            "--unknown-csv", str(tmp_path / "unknown.csv"), "--paired-csv", str(tmp_path / "paired.csv"),
            "--jsonl", str(tmp_path / "items.json"), "--divergence-out", str(tmp_path / "div.csv"),
            "--base-label", "b", "--new-label", "n", "--out", str(tmp_path / "out.csv")]


def _rows(tmp_path: Path) -> list[dict[str, str]]:
    with open(tmp_path / "out.csv", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def test_allowed_change_and_matching_counters_pass(tmp_path: Path) -> None:
    args = _setup(tmp_path, [DDB_LINE, PROV_LINE, P30081, TS_TYPE, TITLE], _counters())
    assert oracle.main(args) == 0
    rows = _rows(tmp_path)
    assert not [r for r in rows if r["match"] == "no"]
    assert any(r["measure"] == "stats_delta" and r["scope"] == "records/timespan/nodes_written" for r in rows)


def test_a_ddbedm_change_fails(tmp_path: Path) -> None:
    args = _setup(tmp_path, [DDB_LINE.replace("lido00003", "lido00007"), PROV_LINE, P30081, TITLE], _counters())
    assert oracle.main(args) == 1
    bad = {(r["measure"], r["scope"]) for r in _rows(tmp_path) if r["match"] == "no"}
    assert ("sha256_ordered", f"<{G}ddbedm>") in bad


def test_a_mocho_change_outside_the_spec_fails(tmp_path: Path) -> None:
    args = _setup(tmp_path, [DDB_LINE, PROV_LINE, CONTRIB], _counters())   # dcterms:title line lost
    assert oracle.main(args) == 1
    bad = {r["scope"] for r in _rows(tmp_path) if r["match"] == "no"}
    assert "<http://purl.org/dc/terms/title>" in bad and "graph/mocho" in bad


def test_counter_and_by_type_mismatches_fail(tmp_path: Path) -> None:
    args = _setup(tmp_path, [DDB_LINE, PROV_LINE, P30081, TITLE],
                  _counters(events_from_view=2, by_type={"lido00007": 1, "lido00012": 1}))
    assert oracle.main(args) == 1
    bad = {r["scope"] for r in _rows(tmp_path) if r["match"] == "no"}
    assert bad == {"events_from_view", "lido00012"}


def test_a_stats_change_outside_the_spec_fails(tmp_path: Path) -> None:
    args = _setup(tmp_path, [DDB_LINE, PROV_LINE, P30081, TITLE], _counters(), {"werk_staging": {"rows": 1}})
    assert oracle.main(args) == 1
    (row,) = [r for r in _rows(tmp_path) if r["measure"] == "stats_paths_changed_outside_spec"]
    assert row["scope"] == "werk_staging" and row["match"] == "no"


def test_refuses_to_overwrite_and_missing_input(tmp_path: Path) -> None:
    args = _setup(tmp_path, [DDB_LINE], _counters())
    (tmp_path / "out.csv").write_text("keep", encoding="utf-8")
    assert oracle.main(args) == 1
    assert (tmp_path / "out.csv").read_text(encoding="utf-8") == "keep"
    (tmp_path / "out.csv").unlink()
    (tmp_path / "paired.csv").unlink()
    assert oracle.main(args) == 1
    assert not (tmp_path / "out.csv").exists()


def test_listed_divergence_adjusts_the_expected_counters(tmp_path: Path) -> None:
    block = _counters(records_paired=2, pairing_skipped_more=0, events_from_view=3, by_type={"lido00007": 3})
    args = _setup(tmp_path, [DDB_LINE, PROV_LINE, P30081, TITLE], block, records=[_dup_record()])
    assert oracle.main(args) == 0
    with open(tmp_path / "div.csv", newline="", encoding="utf-8") as fh:
        div = {(r["obj_id"], r["counter"]): r["delta"] for r in csv.DictReader(fh)}
    assert div == {("D" * 32, "records_paired"): "1", ("D" * 32, "pairing_skipped_more"): "-1",
                   ("D" * 32, "events_from_view"): "2", ("D" * 32, "by_type/lido00007"): "2"}
    sql = {r["scope"]: r["n"] for r in _rows(tmp_path) if r["measure"] == "event_type_view_sql"}
    assert sql["records_paired"] == "1"


def test_unlisted_divergence_still_fails(tmp_path: Path) -> None:
    block = _counters(records_paired=2, pairing_skipped_more=0, events_from_view=3, by_type={"lido00007": 3})
    args = _setup(tmp_path, [DDB_LINE, PROV_LINE, P30081, TITLE], block)
    assert oracle.main(args) == 1
