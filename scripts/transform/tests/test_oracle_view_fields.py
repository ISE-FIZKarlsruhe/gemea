"""Tests for tools/oracle_view_fields.py (sprint-01 draft 51 oracle CSV)."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from transform.tools import oracle_view_fields as oracle

_G = "https://gemea.ise.fiz-karlsruhe.de/graph/"
_P30107 = "<http://rdaregistry.info/Elements/m/datatype/P30107>"
_P30020 = "<http://rdaregistry.info/Elements/m/datatype/P30020>"
_DDBEDM = [f'<urn:a> <urn:p> "x y" <{_G}ddbedm> .', f"<urn:b> <urn:p> <urn:c> <{_G}ddbedm> ."]
_PROV = [f"<urn:a> <urn:q> <urn:d> <{_G}prov> ."]
_MOCHO = [f"<urn:m1> <urn:t> <urn:C> <{_G}mocho> .", f"<urn:m2> <urn:t> <urn:C> <{_G}mocho> ."]
_VIEW = [f'<urn:m1> {_P30107} "2. Aufl." <{_G}mocho> .',
         f'<urn:m1> {_P30020} "Reihe ; 1" <{_G}mocho> .',
         f'<urn:m2> {_P30020} "Reihe ; 2" <{_G}mocho> .']


def _stats(mocho: int, edition: tuple[int, int, int] | None, part_of: tuple[int, int, int] | None) -> dict:
    records: dict = {"processed": 2}
    for key, counts in (("view_edition", edition), ("view_part_of", part_of)):
        if counts is not None:
            records[key] = dict(zip(oracle.STATS_KEYS, counts))
    return {"records": records, "triples": {"by_graph": {"mocho": mocho}}}


def _write_inputs(tmp_path: Path, new_lines: list[str], new_stats: dict) -> list[str]:
    (tmp_path / "base.nq").write_text("\n".join(_DDBEDM + _MOCHO + _PROV) + "\n", encoding="utf-8")
    (tmp_path / "new.nq").write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    (tmp_path / "base-stats.json").write_text(json.dumps(_stats(2, None, None)), encoding="utf-8")
    (tmp_path / "new-stats.json").write_text(json.dumps(new_stats), encoding="utf-8")
    (tmp_path / "sql.csv").write_text(
        "field_key,records_written,values_written,values_rows\nflex_bibl_005,1,1,1\nflex_bibl_004,2,2,2\n",
        encoding="utf-8")
    return ["--base-nq", str(tmp_path / "base.nq"), "--new-nq", str(tmp_path / "new.nq"),
            "--base-stats", str(tmp_path / "base-stats.json"), "--new-stats", str(tmp_path / "new-stats.json"),
            "--sql-csv", str(tmp_path / "sql.csv"), "--base-label", "base", "--new-label", "new",
            "--out", str(tmp_path / "oracle.csv")]


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_matching_runs_give_all_yes(tmp_path: Path) -> None:
    # graph/mocho in another order, view lines in between: still a match
    new_lines = _DDBEDM + [_MOCHO[1], _VIEW[0], _MOCHO[0], _VIEW[1], _VIEW[2]] + _PROV
    args = _write_inputs(tmp_path, new_lines, _stats(5, (1, 1, 0), (2, 2, 0)))
    assert oracle.main(args) == 0
    rows = _rows(tmp_path / "oracle.csv")
    assert all(r["match"] in ("yes", "") for r in rows)
    assert {r["measure"] for r in rows if r["match"] == "yes"} >= {
        "view_edition.records", "view_edition.values", "view_part_of.nq_lines", "triples_mocho",
        "sha256_16_ordered", "sha256_16_multiset", "lines"}
    without_view = [r for r in rows if r["scope"] == oracle.MOCHO_WITHOUT_VIEW and r["measure"] == "lines"]
    assert without_view[0]["base"] == without_view[0]["new"] == "2"


def test_changed_ddbedm_line_is_a_mismatch(tmp_path: Path) -> None:
    new_lines = [_DDBEDM[0].replace("x y", "x z"), _DDBEDM[1]] + _MOCHO + _VIEW + _PROV
    args = _write_inputs(tmp_path, new_lines, _stats(5, (1, 1, 0), (2, 2, 0)))
    assert oracle.main(args) == 1
    bad = {(r["measure"], r["scope"]) for r in _rows(tmp_path / "oracle.csv") if r["match"] == "no"}
    assert bad == {("sha256_16_ordered", f"<{_G}ddbedm>"), ("sha256_16_multiset", f"<{_G}ddbedm>")}


def test_reordered_prov_is_a_mismatch_of_the_ordered_hash_only(tmp_path: Path) -> None:
    base_prov = _PROV + [f"<urn:z> <urn:q> <urn:d> <{_G}prov> ."]
    args = _write_inputs(tmp_path, _DDBEDM + _MOCHO + _VIEW + base_prov[::-1], _stats(5, (1, 1, 0), (2, 2, 0)))
    (tmp_path / "base.nq").write_text("\n".join(_DDBEDM + _MOCHO + base_prov) + "\n", encoding="utf-8")
    assert oracle.main(args) == 1
    bad = {(r["measure"], r["scope"]) for r in _rows(tmp_path / "oracle.csv") if r["match"] == "no"}
    assert bad == {("sha256_16_ordered", f"<{_G}prov>")}


def test_stats_off_from_sql_is_a_mismatch(tmp_path: Path) -> None:
    args = _write_inputs(tmp_path, _DDBEDM + _MOCHO + _VIEW + _PROV, _stats(5, (1, 1, 0), (2, 3, 1)))
    assert oracle.main(args) == 1
    bad = {r["measure"] for r in _rows(tmp_path / "oracle.csv") if r["match"] == "no"}
    assert bad == {"view_part_of.values", "view_part_of.empty_skipped", "view_part_of.nq_lines", "triples_mocho"}


def test_existing_output_is_not_overwritten(tmp_path: Path) -> None:
    args = _write_inputs(tmp_path, _DDBEDM + _MOCHO + _VIEW + _PROV, _stats(5, (1, 1, 0), (2, 2, 0)))
    (tmp_path / "oracle.csv").write_text("keep\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        oracle.main(args)
    assert exc.value.code == 1
    assert (tmp_path / "oracle.csv").read_text(encoding="utf-8") == "keep\n"
    assert oracle.main(args + ["--force"]) == 0


def test_missing_input_exits_1(tmp_path: Path) -> None:
    args = _write_inputs(tmp_path, _DDBEDM, _stats(5, None, None))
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


def test_multiset_hash_ignores_order_and_counts_repeats() -> None:
    a, _, _ = oracle.digest_lines(_DDBEDM)
    b, _, _ = oracle.digest_lines(_DDBEDM[::-1])
    c, _, _ = oracle.digest_lines(_DDBEDM + _DDBEDM[:1])
    graph = f"<{_G}ddbedm>"
    assert a[graph].multiset_hex() == b[graph].multiset_hex() != c[graph].multiset_hex()
    assert a[graph].ordered_hex() != b[graph].ordered_hex()
