"""Tests for tools/oracle_prov_graph_size.py (sprint-01 draft 39 §D oracle)."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from transform.tools import oracle_prov_graph_size as oracle

G = "https://gemea.ise.fiz-karlsruhe.de/graph/"
DDBEDM = [f'<urn:a> <urn:p> "x" <{G}ddbedm> .']
MOCHO = [f'<urn:m> <urn:p> "y" <{G}mocho> .']
SRC = "<https://api.deutsche-digitale-bibliothek.de/2/items/X/source/record>"
PROV_NEW = [f"<urn:c> <urn:q> <urn:d> <{G}prov> .",
            f'{SRC} <http://purl.org/dc/terms/rights> <http://lic/1> <{G}prov> .',
            f'{SRC} <http://purl.org/dc/terms/rights> <http://lic/1> <{G}prov> .']   # binary repeat: allowed


def profile_rows(values: dict[str, tuple[int, int | str]]) -> str:
    lines = ["kind,key,lines,distinct_lines,per_record"]
    for key, (n, distinct) in values.items():
        kind, name = key.split(":", 1)
        lines.append(f"{kind},{name},{n},{distinct},")
    return "\n".join(lines) + "\n"


Profile = dict[str, tuple[int, "int | str"]]

AFTER: Profile = {**{k: (v, v) for k, v in oracle.EXPECTED_AFTER.items()},
         "summary:lines": (3, 2), "summary:duplicate_lines_within_record": (0, ""),
         "part:binaries": (70, 50), "part_predicate:binaries:rights": (70, 50)}
BEFORE: Profile = {**{k: (v, v) for k, v in oracle.EXPECTED_BEFORE.items()},
          "summary:lines": (2, 2), "summary:duplicate_lines_within_record": (30, ""),
          "part:binaries": (100, 50), "part_predicate:binaries:rights": (100, 50)}


def write_run(path: Path, prov: list[str], dispatch: dict[str, Any]) -> None:
    path.mkdir()
    (path / "r.nq").write_text("\n".join(DDBEDM + MOCHO + prov) + "\n", encoding="utf-8")
    stats = {"records": {"processed": 1, "agent_roles": {"lookup": str(path)}},
             "triples": {"total": 2 + len(prov), "by_graph": {"ddbedm": 1, "mocho": 1, "prov": len(prov)}},
             "dispatch": dispatch}
    (path / "r-stats.json").write_text(json.dumps(stats), encoding="utf-8")


def setup(tmp_path: Path, *, prov_new: list[str] | None = None, mocho_new: list[str] | None = None,
          after: dict[str, tuple[int, int | str]] | None = None, multi: int = 4) -> list[str]:
    write_run(tmp_path / "base", [f"<urn:c> <urn:old> <urn:d> <{G}prov> ."] * 2, {"htype_hits": 1})
    write_run(tmp_path / "new", prov_new if prov_new is not None else PROV_NEW,
              {"htype_hits": 1, "prov_source_multi_dataset": multi, "prov_iri_skipped_href": 0})
    if mocho_new is not None:
        nq = tmp_path / "new" / "r.nq"
        nq.write_text("\n".join(DDBEDM + mocho_new + (prov_new or PROV_NEW)) + "\n", encoding="utf-8")
    (tmp_path / "before.csv").write_text(profile_rows(BEFORE), encoding="utf-8")
    (tmp_path / "after.csv").write_text(profile_rows(after or AFTER), encoding="utf-8")
    return ["--base-dir", str(tmp_path / "base"), "--new-dir", str(tmp_path / "new"),
            "--profile-before", str(tmp_path / "before.csv"), "--profile-after", str(tmp_path / "after.csv"),
            "--stem", "r", "--base-label", "b", "--new-label", "n", "--out", str(tmp_path / "o.csv")]


def mismatches(tmp_path: Path) -> list[str]:
    with open(tmp_path / "o.csv", encoding="utf-8", newline="") as fh:
        return [r["measure"] for r in csv.DictReader(fh) if r["match"] == "no"]


def test_matching_runs_pass(tmp_path: Path) -> None:
    assert oracle.main(setup(tmp_path)) == 0
    assert mismatches(tmp_path) == []


def test_changed_mocho_fails(tmp_path: Path) -> None:
    assert oracle.main(setup(tmp_path, mocho_new=[f'<urn:m> <urn:p> "z" <{G}mocho> .'])) == 1
    assert "mocho.ordered" in mismatches(tmp_path)


def test_repeated_non_binary_prov_line_fails(tmp_path: Path) -> None:
    prov = [*PROV_NEW, PROV_NEW[0]]
    after: Profile = {**AFTER, "summary:lines": (4, 2)}
    assert oracle.main(setup(tmp_path, prov_new=prov, after=after)) == 1
    assert mismatches(tmp_path) == ["prov.duplicates_outside_binaries"]


def test_wrong_profile_count_and_binary_drift_fail(tmp_path: Path) -> None:
    after: Profile = {**AFTER, "part_predicate:cho:isPartOf": (1, 1), "part:binaries": (69, 50)}
    assert oracle.main(setup(tmp_path, after=after)) == 1
    assert set(mismatches(tmp_path)) == {"part_predicate:cho:isPartOf", "part:binaries"}


def test_multi_dataset_counter_checked(tmp_path: Path) -> None:
    assert oracle.main(setup(tmp_path, multi=3)) == 1
    assert mismatches(tmp_path) == ["dispatch.prov_source_multi_dataset"]


def test_graph_of_and_is_binary() -> None:
    assert oracle.graph_of(PROV_NEW[0]) == "prov"
    assert oracle.is_binary(PROV_NEW[1])
    assert not oracle.is_binary(f"{SRC} <http://purl.org/dc/terms/conformsTo> <http://x/> <{G}prov> .")


def test_existing_output_refused(tmp_path: Path) -> None:
    args = setup(tmp_path)
    (tmp_path / "o.csv").write_text("x", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        oracle.main(args)
    assert exc.value.code == 1


def test_missing_profile_refused(tmp_path: Path) -> None:
    args = setup(tmp_path)
    (tmp_path / "after.csv").unlink()
    with pytest.raises(SystemExit):
        oracle.main(args)
