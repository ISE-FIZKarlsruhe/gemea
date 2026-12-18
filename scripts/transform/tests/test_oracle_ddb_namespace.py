"""Tests for tools/oracle_ddb_namespace.py (sprint-01 drafts 01 and 03 oracle)."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from transform.tools import oracle_ddb_namespace as oracle

G = "https://gemea.ise.fiz-karlsruhe.de/graph/"
D = "http://www.deutsche-digitale-bibliothek.de/"
AGG_OLD = f'<urn:cho> <{D}aggregationEntity> "true" <{G}ddbedm> .\n'
POS_OLD = f'<urn:pt> <{D}hierarchyPosition> "001" <{G}ddbedm> .\n'
AGG_NEW = AGG_OLD.replace(f"{D}aggregationEntity", f"{D}edm/aggregationEntity")
POS_NEW = POS_OLD.replace(f"{D}hierarchyPosition", f"{D}edm/hierarchyPosition")
OTHER = f"<urn:cho> <{D}edm/hierarchyType> <urn:t> <{G}ddbedm> .\n"
MOCHO = f"<urn:m> <http://x/p> <urn:b> <{G}mocho> .\n"
PROV = f"<urn:a> <http://x/q> <urn:b> <{G}prov> .\n"
BASE = [AGG_OLD, OTHER, POS_OLD, MOCHO, PROV]
NEW = [AGG_NEW, OTHER, POS_NEW, MOCHO, PROV]
SQL = ("property,sector,sector_label,class,property_iri,n_values,n_records\n"
       "aggregationEntity,,All,All,x,1,1\nhierarchyPosition,,All,All,x,1,1\n"
       "aggregationEntity,1,Archive,All,x,9,9\n")


def _stats(new: bool, extra: int = 0) -> dict[str, Any]:
    prefix = "ddb:edm/" if new else "ddb:"
    props = {f"{prefix}aggregationEntity": 1, f"{prefix}hierarchyPosition": 1, "ddb:edm/hierarchyType": 1 + extra}
    return {"ddbedm_vocab": {"properties_all": props}}


def _run(tmp_path: Path, new: list[str], new_stats: dict[str, Any], sql: str = SQL
         ) -> tuple[int, list[dict[str, str]]]:
    (tmp_path / "b.nq").write_text("".join(BASE), encoding="utf-8")
    (tmp_path / "n.nq").write_text("".join(new), encoding="utf-8")
    (tmp_path / "b.json").write_text(json.dumps(_stats(False)), encoding="utf-8")
    (tmp_path / "n.json").write_text(json.dumps(new_stats), encoding="utf-8")
    (tmp_path / "sql.csv").write_text(sql, encoding="utf-8")
    out = tmp_path / "out.csv"
    code = oracle.main(["--base-nq", str(tmp_path / "b.nq"), "--new-nq", str(tmp_path / "n.nq"),
                        "--base-stats", str(tmp_path / "b.json"), "--new-stats", str(tmp_path / "n.json"),
                        "--sql-csv", str(tmp_path / "sql.csv"), "--base-label", "b", "--new-label", "n",
                        "--out", str(out), "--force"])
    with open(out, newline="", encoding="utf-8") as fh:
        return code, list(csv.DictReader(fh))


def test_correct_rename_passes_every_row(tmp_path: Path) -> None:
    code, rows = _run(tmp_path, NEW, _stats(True))
    assert code == 0
    assert not [r for r in rows if r["match"] == "no"]
    assert any(r["measure"] == "pred_lines_base_vs_sql" and r["match"] == "yes" for r in rows)


def test_line_order_in_ddbedm_does_not_matter(tmp_path: Path) -> None:
    code, _ = _run(tmp_path, [POS_NEW, OTHER, AGG_NEW, MOCHO, PROV], _stats(True))
    assert code == 0


def test_unrenamed_line_fails(tmp_path: Path) -> None:
    code, rows = _run(tmp_path, [AGG_OLD, OTHER, POS_NEW, MOCHO, PROV], _stats(True))
    assert code == 1
    failed = {(r["measure"], r["scope"]) for r in rows if r["match"] == "no"}
    assert ("pred_lines", f"<{D}aggregationEntity>") in failed
    assert ("ddbedm_multiset_after_mapping", "graph/ddbedm") in failed


def test_changed_object_fails_multiset(tmp_path: Path) -> None:
    code, rows = _run(tmp_path, [AGG_NEW.replace('"true"', '"false"'), OTHER, POS_NEW, MOCHO, PROV], _stats(True))
    assert code == 1
    assert [r["measure"] for r in rows if r["match"] == "no"] == ["ddbedm_multiset_after_mapping"]


def test_changed_mocho_graph_fails(tmp_path: Path) -> None:
    code, rows = _run(tmp_path, [AGG_NEW, OTHER, POS_NEW, MOCHO.replace("urn:b", "urn:c"), PROV], _stats(True))
    assert code == 1
    assert ("sha256_ordered", f"<{G}mocho>") in {(r["measure"], r["scope"]) for r in rows if r["match"] == "no"}


def test_other_stats_change_fails(tmp_path: Path) -> None:
    code, rows = _run(tmp_path, NEW, _stats(True, extra=1))
    assert code == 1
    other = next(r for r in rows if r["measure"] == "stats_ddbedm_vocab_other_changed")
    assert other["scope"] == "ddb:edm/hierarchyType"


def test_base_count_off_sql_fails(tmp_path: Path) -> None:
    code, rows = _run(tmp_path, NEW, _stats(True), sql=SQL.replace("aggregationEntity,,All,All,x,1", "aggregationEntity,,All,All,x,2"))
    assert code == 1
    assert [r["scope"] for r in rows if r["match"] == "no"] == [f"<{D}aggregationEntity>"]


def test_existing_output_is_kept_without_force(tmp_path: Path) -> None:
    out = tmp_path / "out.csv"
    out.write_text("keep", encoding="utf-8")
    code = oracle.main(["--base-nq", str(out), "--new-nq", str(out), "--base-stats", str(out),
                        "--new-stats", str(out), "--sql-csv", str(out), "--base-label", "b",
                        "--new-label", "n", "--out", str(out)])
    assert code == 1
    assert out.read_text(encoding="utf-8") == "keep"
