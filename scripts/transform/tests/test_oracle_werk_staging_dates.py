"""Tests for tools/oracle_werk_staging_dates.py (werk_staging dc_date and dc_issued oracle CSV)."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from transform.tools import oracle_werk_staging_dates as oracle

duckdb = pytest.importorskip("duckdb")

_STEM = "run"
_OLD = ("ddb_obj_id VARCHAR PRIMARY KEY, cho_uri VARCHAR, target_class VARCHAR, dc_title VARCHAR, "
        "dc_alternative VARCHAR[], dc_created VARCHAR, creator_uris VARCHAR[], creator_literals VARCHAR[], "
        "type_group VARCHAR, gnd_classes VARCHAR[], sector INTEGER, htype VARCHAR, has_type VARCHAR[], "
        "has_type_label VARCHAR[]")
_NQ = '<urn:a> <urn:p> "x" <urn:g> .\n'
_STATS = {"records": {"processed": 2}, "triples": {"total": 1}, "dispatch": {"fallback_d9": 0}}


def _run_dir(path: Path, new: bool, nq: str = _NQ, created: str = "1808",
             dates: list[list[str]] | None = None) -> Path:
    path.mkdir()
    (path / f"{_STEM}.nq").write_text(nq, encoding="utf-8")
    (path / f"{_STEM}-stats.json").write_text(json.dumps(_STATS), encoding="utf-8")
    con = duckdb.connect(str(path / f"{_STEM}-werk-staging.duckdb"))
    if new:
        con.execute(f"CREATE TABLE werk_staging ({_OLD}, dc_date VARCHAR[], dc_issued VARCHAR[])")
        issued = dates or [["1808", "1809"], []]
        con.execute("INSERT INTO werk_staging (ddb_obj_id, dc_created, dc_date, dc_issued) VALUES "
                    "('a', ?, ['1808', '1832'], ?), ('b', '', [], ?)", [created, issued[0], issued[1]])
    else:
        con.execute(f"CREATE TABLE werk_staging ({_OLD})")
        con.execute("INSERT INTO werk_staging (ddb_obj_id, dc_created) VALUES ('a', '1808'), ('b', '')")
    con.close()
    return path


def _args(tmp_path: Path, base: Path, new: Path, *extra: str) -> list[str]:
    return ["--base-dir", str(base), "--new-dir", str(new), "--stem", _STEM, "--base-label", "base",
            "--new-label", "new", "--out", str(tmp_path / "out.csv"), *extra]


def _rows(tmp_path: Path) -> dict[str, dict[str, str]]:
    with open(tmp_path / "out.csv", encoding="utf-8", newline="") as f:
        return {r["measure"]: r for r in csv.DictReader(f)}


def test_unchanged_graphs_and_rows_pass(tmp_path: Path) -> None:
    base, new = _run_dir(tmp_path / "b", False), _run_dir(tmp_path / "n", True)
    assert oracle.main(_args(tmp_path, base, new, "--expect-rows", "2")) == 0
    rows = _rows(tmp_path)
    assert rows["dc_issued.rows_non_empty"]["new"] == "1"
    assert rows["dc_issued.rows_more_than_one"]["new"] == "1"
    assert rows["dc_issued.max_length"]["new"] == "2"
    assert rows["dc_date.values"]["new"] == "2"


def test_changed_nq_fails(tmp_path: Path) -> None:
    base = _run_dir(tmp_path / "b", False)
    new = _run_dir(tmp_path / "n", True, nq=_NQ + '<urn:b> <urn:p> "y" <urn:g> .\n')
    assert oracle.main(_args(tmp_path, base, new)) == 1


def test_changed_old_column_fails(tmp_path: Path) -> None:
    base, new = _run_dir(tmp_path / "b", False), _run_dir(tmp_path / "n", True, created="1809")
    assert oracle.main(_args(tmp_path, base, new)) == 1
    assert _rows(tmp_path)["werk_staging_rows_only_new"]["new"] == "1"


def test_wrong_expected_rows_fails(tmp_path: Path) -> None:
    base, new = _run_dir(tmp_path / "b", False), _run_dir(tmp_path / "n", True)
    assert oracle.main(_args(tmp_path, base, new, "--expect-rows", "16026")) == 1


def test_existing_output_needs_force(tmp_path: Path) -> None:
    base, new = _run_dir(tmp_path / "b", False), _run_dir(tmp_path / "n", True)
    (tmp_path / "out.csv").write_text("keep", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        oracle.main(_args(tmp_path, base, new))
    assert exc.value.code == 1
    assert (tmp_path / "out.csv").read_text(encoding="utf-8") == "keep"
    assert oracle.main(_args(tmp_path, base, new, "--force")) == 0


def test_missing_run_file_exits_1(tmp_path: Path) -> None:
    base, new = _run_dir(tmp_path / "b", False), _run_dir(tmp_path / "n", True)
    (new / f"{_STEM}.nq").unlink()
    with pytest.raises(SystemExit) as exc:
        oracle.main(_args(tmp_path, base, new))
    assert exc.value.code == 1


def test_missing_argument_exits_2() -> None:
    with pytest.raises(SystemExit) as exc:
        oracle.main(["--base-dir", "x"])
    assert exc.value.code == 2


def test_file_digest_streams_in_blocks(tmp_path: Path) -> None:
    path = tmp_path / "big.bin"
    path.write_bytes(b"a" * (oracle.BLOCK_SIZE + 3))
    size, digest = oracle.file_digest(path)
    assert size == oracle.BLOCK_SIZE + 3 and len(digest) == oracle.HEX_DIGITS


def test_lookup_path_is_ignored_other_stats_are_not() -> None:
    base = {"records": {"agent_roles": {"lookup": "/a/lookup.csv", "values": {"x": 1}}}}
    assert oracle.without_paths(base) == {"records": {"agent_roles": {"values": {"x": 1}}}}
    assert base["records"]["agent_roles"]["lookup"] == "/a/lookup.csv"   # input untouched
    assert oracle.without_paths({"triples": {"total": 1}}) == {"triples": {"total": 1}}
