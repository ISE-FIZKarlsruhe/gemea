"""Tests for tools/oracle_dc_identifier_anyuri.py (sprint-01 draft 32 §G oracle CSV)."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from transform.tools import oracle_dc_identifier_anyuri as oracle

_STEM = "run"
_NQ = '<urn:a> <urn:p> "x" <urn:g> .\n'


def _stats(counter: int | None, lookup: str = "/a/lookup.csv", fallback: int = 0) -> dict[str, Any]:
    dispatch: dict[str, Any] = {"fallback_d9": fallback}
    if counter is not None:
        for name in oracle.COUNTERS:
            dispatch[name] = counter
    return {"records": {"agent_roles": {"lookup": lookup}}, "triples": {"total": 1}, "dispatch": dispatch}


def _run_dir(path: Path, stats: dict[str, Any], nq: str = _NQ) -> Path:
    path.mkdir()
    (path / f"{_STEM}.nq").write_text(nq, encoding="utf-8")
    (path / f"{_STEM}-stats.json").write_text(json.dumps(stats), encoding="utf-8")
    return path


def _args(tmp_path: Path, base: Path, new: Path, *extra: str) -> list[str]:
    return ["--base-dir", str(base), "--new-dir", str(new), "--stem", _STEM, "--base-label", "base",
            "--new-label", "new", "--out", str(tmp_path / "out.csv"), *extra]


def test_identical_runs_with_counter_zero_pass(tmp_path: Path) -> None:
    base = _run_dir(tmp_path / "b", _stats(None))
    new = _run_dir(tmp_path / "n", _stats(0, lookup="/other/checkout/lookup.csv"))
    assert oracle.main(_args(tmp_path, base, new)) == 0
    with open(tmp_path / "out.csv", encoding="utf-8", newline="") as f:
        rows = {r["measure"]: r for r in csv.DictReader(f)}
    assert all(rows[f"dispatch.{name}"]["new"] == "0" for name in oracle.COUNTERS)


def test_counter_above_zero_fails(tmp_path: Path) -> None:
    base, new = _run_dir(tmp_path / "b", _stats(None)), _run_dir(tmp_path / "n", _stats(1))
    assert oracle.main(_args(tmp_path, base, new)) == 1


def test_changed_nq_fails(tmp_path: Path) -> None:
    base = _run_dir(tmp_path / "b", _stats(None))
    new = _run_dir(tmp_path / "n", _stats(0), nq=_NQ + '<urn:b> <urn:p> "y" <urn:g> .\n')
    assert oracle.main(_args(tmp_path, base, new)) == 1


def test_other_dispatch_change_fails(tmp_path: Path) -> None:
    base, new = _run_dir(tmp_path / "b", _stats(None)), _run_dir(tmp_path / "n", _stats(0, fallback=3))
    assert oracle.main(_args(tmp_path, base, new)) == 1


def test_expected_count_skips_identity_rows(tmp_path: Path) -> None:
    base = _run_dir(tmp_path / "b", _stats(None))
    new = _run_dir(tmp_path / "n", _stats(2), nq=_NQ + '<urn:b> <urn:p> "y" <urn:g> .\n')
    assert oracle.main(_args(tmp_path, base, new, "--expect-count", "2")) == 0


def test_existing_output_needs_force(tmp_path: Path) -> None:
    base, new = _run_dir(tmp_path / "b", _stats(None)), _run_dir(tmp_path / "n", _stats(0))
    (tmp_path / "out.csv").write_text("keep", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        oracle.main(_args(tmp_path, base, new))
    assert exc.value.code == 1
    assert (tmp_path / "out.csv").read_text(encoding="utf-8") == "keep"
    assert oracle.main(_args(tmp_path, base, new, "--force")) == 0


def test_missing_run_file_exits_1(tmp_path: Path) -> None:
    base, new = _run_dir(tmp_path / "b", _stats(None)), _run_dir(tmp_path / "n", _stats(0))
    (new / f"{_STEM}-stats.json").unlink()
    with pytest.raises(SystemExit) as exc:
        oracle.main(_args(tmp_path, base, new))
    assert exc.value.code == 1


def test_missing_argument_exits_2() -> None:
    with pytest.raises(SystemExit) as exc:
        oracle.main(["--base-dir", "x"])
    assert exc.value.code == 2


def test_comparable_leaves_input_untouched() -> None:
    stats = _stats(0)
    assert oracle.comparable(stats)["dispatch"] == {"fallback_d9": 0}
    assert all(stats["dispatch"][name] == 0 for name in oracle.COUNTERS)


def test_internal_id_counter_above_zero_fails(tmp_path: Path) -> None:
    stats = _stats(0)
    stats["dispatch"]["dc_identifier_internal_id_as_literal"] = 1
    base, new = _run_dir(tmp_path / "b", _stats(None)), _run_dir(tmp_path / "n", stats)
    assert oracle.main(_args(tmp_path, base, new)) == 1
