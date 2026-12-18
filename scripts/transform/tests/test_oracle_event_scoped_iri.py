"""Tests for tools/oracle_event_scoped_iri.py (sprint-01 draft 08, gemea #12)."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pytest

from transform.tools import oracle_event_scoped_iri as oracle

G_DDBEDM = "<https://gemea.ise.fiz-karlsruhe.de/graph/ddbedm>"
G_MOCHO = "<https://gemea.ise.fiz-karlsruhe.de/graph/mocho>"
G_PROV = "<https://gemea.ise.fiz-karlsruhe.de/graph/prov>"
TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
EVENT = "<http://www.europeana.eu/schemas/edm/Event>"
HAS_MET = "<http://www.europeana.eu/schemas/edm/hasMet>"
PRESENT = "<http://www.europeana.eu/schemas/edm/wasPresentAt>"
HAPPENED = "<http://www.europeana.eu/schemas/edm/happenedAt>"
ITEM = "http://www.deutsche-digitale-bibliothek.de/item/"
A, B, E = "A" * 32, "B" * 32, "E" * 32
AGENT = "<urn:ddbedm:" + "G" * 32 + ">"


def _q(s: str, p: str, o: str, g: str = G_DDBEDM) -> str:
    return f"{s} {p} {o} {g} ."


def _record(obj: str, event: str, place: str) -> list[str]:
    return [_q(f"<{ITEM}{obj}>", HAS_MET, event), _q(event, TYPE, EVENT), _q(event, HAPPENED, place),
            _q(AGENT, PRESENT, event)]


SHARED = ['<x> <y> "mocho" ' + G_MOCHO + " .", "<p> <q> <r> " + G_PROV + " ."]
BASE = _record(A, f"<urn:ddbedm:{E}>", "<urn:ddbedm:L1>") + _record(B, f"<urn:ddbedm:{E}>", "<urn:ddbedm:L2>") + SHARED
NEW = (_record(A, f"<urn:ddbedm:{A}:{E}>", "<urn:ddbedm:L1>")
       + _record(B, f"<urn:ddbedm:{B}:{E}>", "<urn:ddbedm:L2>") + SHARED)
STATS = {"run": {"timestamp": "x"}, "records": {"total": 2}}


def _write(tmp: Path, name: str, lines: list[str]) -> Path:
    path = tmp / name
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _run(tmp: Path, base: list[str], new: list[str], new_stats: dict[str, Any] | None = None,
         before: int = 1, after: int = 2, extra: list[str] | None = None) -> tuple[int, dict[str, list[str]]]:
    args = ["--base-nq", str(_write(tmp, "base.nq", base)), "--new-nq", str(_write(tmp, "new.nq", new)),
            "--base-stats", str(_write(tmp, "b.json", [json.dumps(STATS)])),
            "--new-stats", str(_write(tmp, "n.json", [json.dumps(new_stats or STATS)])),
            "--expect-before", str(before), "--expect-after", str(after),
            "--base-label", "base", "--new-label", "new", "--out", str(tmp / "out.csv"), "--force", *(extra or [])]
    code = oracle.main(args)
    with (tmp / "out.csv").open(encoding="utf-8") as f:
        rows = list(csv.reader(f))
    return code, {f"{r[0]} | {r[1]}": r for r in rows[1:]}


def test_scoped_run_matches(tmp_path: Path) -> None:
    code, rows = _run(tmp_path, BASE, NEW, extra=["--expect-hasmet", "2"])
    assert code == 0
    assert all(r[5] in ("yes", "") for r in rows.values())
    assert rows[f"rdf:type edm:Event lines | {G_DDBEDM}"][2:4] == ["2", "2"]
    assert rows[f"distinct scoped Event subjects, 32-char IDs | {G_DDBEDM}"][3] == "2"


def test_unchanged_run_fails(tmp_path: Path) -> None:
    code, rows = _run(tmp_path, BASE, BASE)
    assert code == 1
    assert rows[f"edm:hasMet links to an unscoped Event IRI | {G_DDBEDM}"][5] == "no"
    assert rows[f"terms <urn:ddbedm:<base Event ID>> as subject or object | {G_DDBEDM}"][5] == "no"


def test_hasmet_to_other_record_flagged(tmp_path: Path) -> None:
    new = [line.replace(f"<{ITEM}{B}> {HAS_MET} <urn:ddbedm:{B}:{E}>", f"<{ITEM}{B}> {HAS_MET} <urn:ddbedm:{A}:{E}>")
           for line in NEW]
    code, rows = _run(tmp_path, BASE, new)
    assert code == 1
    assert rows[f"edm:hasMet links to another record's Event | {G_DDBEDM}"][3] == "1"


def test_mocho_change_flagged(tmp_path: Path) -> None:
    new = [*NEW[:-2], '<x> <y> "changed" ' + G_MOCHO + " .", NEW[-1]]
    code, rows = _run(tmp_path, BASE, new)
    assert code == 1
    assert rows[f"sha256_16_ordered | {G_MOCHO}"][5] == "no"


def test_predicate_count_change_flagged(tmp_path: Path) -> None:
    code, rows = _run(tmp_path, BASE, [*NEW, _q(AGENT, PRESENT, f"<urn:ddbedm:{A}:{E}>")])
    assert code == 1
    assert rows[f"predicates with a different line count | {G_DDBEDM}"][3] == "1"


def test_stats_difference_flagged(tmp_path: Path) -> None:
    code, rows = _run(tmp_path, BASE, NEW, new_stats={"run": {"timestamp": "y"}, "records": {"total": 3}})
    assert code == 1
    assert rows["stats keys with a different value | run stats; run left out"][3] == "records/total"


def test_wrong_expected_counts_fail(tmp_path: Path) -> None:
    code, _ = _run(tmp_path, BASE, NEW, before=5)
    assert code == 1
    code, _ = _run(tmp_path, BASE, NEW, after=5)
    assert code == 1


def test_refuses_to_overwrite(tmp_path: Path) -> None:
    (tmp_path / "out.csv").write_text("keep", encoding="utf-8")
    args = ["--base-nq", str(_write(tmp_path, "b.nq", BASE)), "--new-nq", str(_write(tmp_path, "n.nq", NEW)),
            "--base-stats", str(_write(tmp_path, "b.json", [json.dumps(STATS)])),
            "--new-stats", str(_write(tmp_path, "n.json", [json.dumps(STATS)])),
            "--expect-before", "1", "--expect-after", "2", "--base-label", "b", "--new-label", "n",
            "--out", str(tmp_path / "out.csv")]
    with pytest.raises(SystemExit, match="exists"):
        oracle.main(args)
    assert (tmp_path / "out.csv").read_text(encoding="utf-8") == "keep"


def test_missing_input_fails(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="not found"):
        oracle.main(["--base-nq", str(tmp_path / "none.nq"), "--new-nq", str(tmp_path / "none.nq"),
                     "--base-stats", "x", "--new-stats", "y", "--expect-before", "1", "--expect-after", "1",
                     "--base-label", "b", "--new-label", "n", "--out", str(tmp_path / "o.csv")])


def test_split_quad_literal_with_blanks() -> None:
    assert oracle.split_quad(f'<s> <p> "a b c" {G_MOCHO} .') == ("<s>", "<p>", '"a b c"', G_MOCHO)
    assert oracle.split_quad("not a quad") is None


def test_in_record_repeat_reported_not_failed(tmp_path: Path) -> None:
    repeat = _q(f"<urn:ddbedm:{A}:{E}>", TYPE, EVENT)
    code, rows = _run(tmp_path, [*BASE, _q(f"<urn:ddbedm:{E}>", TYPE, EVENT)], [*NEW, repeat])
    assert code == 0
    assert rows[f"rdf:type edm:Event lines repeating a subject | {G_DDBEDM}; new: one record lists the event twice"][2:4] \
        == ["2", "1"]


def test_unscoped_repeat_fails(tmp_path: Path) -> None:
    http = "<http://example.org/event/1>"
    code, rows = _run(tmp_path, [*BASE, _q(http, TYPE, EVENT), _q(http, TYPE, EVENT)],
                      [*NEW, _q(http, TYPE, EVENT), _q(http, TYPE, EVENT)])
    assert code == 1
    assert rows[f"repeated Event subjects not scoped by a record | {G_DDBEDM}"][3] == "1"


def test_checkout_path_left_out_of_stats() -> None:
    base: dict[str, Any] = {"run": {"t": 1}, "records": {"agent_roles": {"lookup": "/a/x.csv", "n": 1}}}
    new: dict[str, Any] = {"run": {"t": 2}, "records": {"agent_roles": {"lookup": "/b/x.csv", "n": 1}}}
    assert oracle.stats_diff(base, new) == []
    new["records"]["agent_roles"]["n"] = 2
    assert oracle.stats_diff(base, new) == ["records/agent_roles/n"]
