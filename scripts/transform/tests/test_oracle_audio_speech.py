"""Tests for tools/oracle_audio_speech.py (sprint-01 draft 33 oracle CSV)."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from transform.tools import oracle_audio_speech as oracle

_G = "https://gemea.ise.fiz-karlsruhe.de/graph/"
_M = f"<{_G}mocho>"
_T = oracle.RDF_TYPE
_DDBEDM = [f'<urn:a> <urn:p> "x y" <{_G}ddbedm> .']
_PROV = [f"<urn:a> <urn:q> <urn:d> <{_G}prov> ."]
_S1, _S2 = "<https://gemea.ise.fiz-karlsruhe.de/mocho/S1>", "<https://gemea.ise.fiz-karlsruhe.de/mocho/S2>"
_BASE_MOCHO = [f"{_S1} {_T} {oracle.MO_MANI} {_M} .", f"{_S2} {_T} {oracle.MO_MANI} {_M} .",
               f'{_S1} <urn:title> "Predigt" {_M} .']
_NEW_MOCHO = [f"{_S1} {_T} {oracle.ACO_AUDIO} {_M} .", f"{_S2} {_T} {oracle.MO_MANI} {_M} .",
              f'{_S1} <urn:title> "Predigt" {_M} .']


def _stats(override: int | None, mo: int, aco: int) -> dict[str, Any]:
    dispatch: dict[str, Any] = {"manifestation_classes": {"mo:MusicalManifestation": mo,
                                                          "aco:AudioManifestation": aco}}
    if override is not None:
        dispatch["audio_speech_override"] = override
    return {"dispatch": dispatch}


def _write_inputs(tmp_path: Path, new_lines: list[str], new_stats: dict[str, Any],
                  sql_rows: str = "5,(any),1,2,S1\n5,Sprechplatte,1,2,S1\n") -> list[str]:
    (tmp_path / "base.nq").write_text("\n".join(_DDBEDM + _BASE_MOCHO + _PROV) + "\n", encoding="utf-8")
    (tmp_path / "new.nq").write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    (tmp_path / "base-stats.json").write_text(json.dumps(_stats(None, 2, 0)), encoding="utf-8")
    (tmp_path / "new-stats.json").write_text(json.dumps(new_stats), encoding="utf-8")
    (tmp_path / "sql.csv").write_text("sector,term,n_records,n_group_a_records,example_obj_id\n" + sql_rows,
                                      encoding="utf-8")
    return ["--base-nq", str(tmp_path / "base.nq"), "--new-nq", str(tmp_path / "new.nq"),
            "--base-stats", str(tmp_path / "base-stats.json"), "--new-stats", str(tmp_path / "new-stats.json"),
            "--sql-csv", str(tmp_path / "sql.csv"), "--base-label", "base", "--new-label", "new",
            "--out", str(tmp_path / "out.csv")]


def _rows(tmp_path: Path) -> dict[tuple[str, str], dict[str, str]]:
    with open(tmp_path / "out.csv", encoding="utf-8", newline="") as f:
        return {(r["measure"], r["scope"]): r for r in csv.DictReader(f)}


def test_expected_change_passes(tmp_path: Path) -> None:
    args = _write_inputs(tmp_path, _DDBEDM + _NEW_MOCHO + _PROV, _stats(1, 1, 1))
    assert oracle.main(args) == 0
    rows = _rows(tmp_path)
    ids = next(r for (m, _s), r in rows.items() if m == "overridden_subject_ids")
    assert ids["new"] == "S1"
    assert all(r["match"] in ("yes", "") for r in rows.values())


def test_ddbedm_change_fails(tmp_path: Path) -> None:
    changed = [f'<urn:a> <urn:p> "x z" <{_G}ddbedm> .']
    args = _write_inputs(tmp_path, changed + _NEW_MOCHO + _PROV, _stats(1, 1, 1))
    assert oracle.main(args) == 1


def test_other_mocho_change_fails(tmp_path: Path) -> None:
    extra = [f'{_S2} <urn:title> "Oper" {_M} .']
    args = _write_inputs(tmp_path, _DDBEDM + _NEW_MOCHO + extra + _PROV, _stats(1, 1, 1))
    assert oracle.main(args) == 1


def test_wrong_override_count_fails(tmp_path: Path) -> None:
    args = _write_inputs(tmp_path, _DDBEDM + _NEW_MOCHO + _PROV, _stats(2, 1, 1))
    assert oracle.main(args) == 1


def test_expected_sums_any_rows_over_sectors(tmp_path: Path) -> None:
    path = tmp_path / "sql.csv"
    path.write_text("sector,term,n_records,n_group_a_records,example_obj_id\n"
                    "4,(any),2,9,X\n5,(any),3,9,Y\n5,Rede,3,9,Y\n", encoding="utf-8")
    assert oracle.read_expected_overrides(path) == 5


def test_csv_without_any_row_exits_1(tmp_path: Path) -> None:
    args = _write_inputs(tmp_path, _DDBEDM + _NEW_MOCHO + _PROV, _stats(1, 1, 1), sql_rows="5,Rede,1,2,S1\n")
    with pytest.raises(SystemExit) as exc:
        oracle.main(args)
    assert exc.value.code == 1


def test_existing_output_needs_force(tmp_path: Path) -> None:
    args = _write_inputs(tmp_path, _DDBEDM + _NEW_MOCHO + _PROV, _stats(1, 1, 1))
    (tmp_path / "out.csv").write_text("keep", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        oracle.main(args)
    assert exc.value.code == 1
    assert (tmp_path / "out.csv").read_text(encoding="utf-8") == "keep"
    assert oracle.main(args + ["--force"]) == 0


def test_missing_input_exits_1(tmp_path: Path) -> None:
    args = _write_inputs(tmp_path, _DDBEDM, _stats(1, 1, 1))
    (tmp_path / "new.nq").unlink()
    with pytest.raises(SystemExit) as exc:
        oracle.main(args)
    assert exc.value.code == 1


def test_missing_argument_exits_2() -> None:
    with pytest.raises(SystemExit) as exc:
        oracle.main(["--base-nq", "x.nq"])
    assert exc.value.code == 2


def test_malformed_line_raises() -> None:
    with pytest.raises(ValueError):
        oracle.digest_lines(["<urn:a> <urn:p> <urn:b>"])


def test_literal_with_blanks_splits_correctly() -> None:
    assert oracle.split_quad(f'<urn:a> <urn:p> "a b . c" {_M} .') == ("<urn:a>", "<urn:p>", '"a b . c"', _M)
