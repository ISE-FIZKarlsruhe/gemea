"""Tests for tools/oracle_prescan_bulk.py (sprint-01 draft 39 amendment 1 oracle)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from transform.tools import oracle_prescan_bulk as oracle


def _outdir(path: Path, facts: list[tuple[str, str, str | None]], nq: str, parquet: bytes = b"PAR1") -> Path:
    duckdb = pytest.importorskip("duckdb")
    path.mkdir()
    conn = duckdb.connect(str(path / "prov.duckdb"))
    conn.execute("CREATE TABLE prov_facts (subject_uri VARCHAR, kind VARCHAR, value VARCHAR)")
    conn.execute("CREATE TABLE prov_entities (uri VARCHAR PRIMARY KEY, etype VARCHAR)")
    conn.executemany("INSERT INTO prov_facts VALUES (?, ?, ?)", facts)
    conn.close()
    for name, table in (("concepts.duckdb", "concept_labels"), ("agents.duckdb", "agent_labels")):
        conn = duckdb.connect(str(path / name))
        conn.execute(f"CREATE TABLE {table} (uri VARCHAR PRIMARY KEY, label VARCHAR)")
        conn.execute(f"INSERT INTO {table} VALUES ('urn:x', NULL)")
        conn.close()
    (path / "gf.parquet").write_bytes(parquet)
    (path / "prov-shared.nq").write_text(nq, encoding="utf-8")
    (path / "regen.log").write_text("2026-12-16 18:00:00 INFO prov_source_multi_dataset=0 prov_dataset_multi_type=1\n",
                                    encoding="utf-8")
    (path / "time.txt").write_text("prescan_s=10 regen_s=2\n", encoding="utf-8")
    return path


def test_same_rows_in_another_order_match_and_a_changed_value_does_not(tmp_path: Path) -> None:
    facts = [("urn:a", "k", "1"), ("urn:b", "k", None)]
    base = _outdir(tmp_path / "b", facts, "<a> <p> <b> .\n<c> <p> <d> .\n")
    same = _outdir(tmp_path / "s", facts[::-1], "<c> <p> <d> .\n<a> <p> <b> .\n")
    assert not [r for r in oracle.compare(base, same) if r[5] == "no"]
    other = _outdir(tmp_path / "o", [("urn:a", "k", "1"), ("urn:b", "k", "")], "<a> <p> <b> .\n<c> <p> <d> .\n",
                    parquet=b"PAR2")
    bad = {(r[0], r[1]) for r in oracle.compare(base, other) if r[5] == "no"}
    assert bad == {("sorted_rows_sha256", "prov_facts"), ("parquet_sha256", "gf.parquet")}
