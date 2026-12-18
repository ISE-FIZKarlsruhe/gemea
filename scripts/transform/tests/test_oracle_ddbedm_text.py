"""Tests for tools/oracle_ddbedm_text.py (sprint-01 draft 42 oracle CSV)."""

from __future__ import annotations

import csv
import gzip
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from transform.tools import oracle_ddbedm_text as oracle

_G = "https://gemea.ise.fiz-karlsruhe.de/graph/"
_ITEM = "http://www.deutsche-digitale-bibliothek.de/item/"
_DC = "http://purl.org/dc/elements/1.1/"
_SH = "http://www.w3.org/ns/shacl#"
_Q = "https://gemea.ise.fiz-karlsruhe.de/shapes/quality#"
_BASE_DDBEDM = [f"<{_ITEM}A> <{_DC}creator> <http://d-nb.info/gnd/1> <{_G}ddbedm> .",
                f"<{_ITEM}A> <{_DC}type> <http://d-nb.info/gnd/2> <{_G}ddbedm> ."]
_ADDED = [f'<{_ITEM}A> <{_DC}creator> "Goethe (Autor)"@ger <{_G}ddbedm> .',
          f'<{_ITEM}A> <{_DC}type> "Brief"@ger <{_G}ddbedm> .']
_OTHER = [f"<urn:m> <urn:t> <urn:C> <{_G}mocho> .", f"<urn:a> <urn:q> <urn:d> <{_G}prov> ."]


def _report(results: list[tuple[str, str, str]]) -> bytes:
    """A gzipped N-Triples report with one result node per (shape, severity, record)."""
    lines = []
    for i, (shape, severity, record) in enumerate(results):
        node = f"_:r{i}"
        lines += [f"{node} <{_SH}sourceShape> <{_Q}{shape}> .", f"{node} <{_SH}resultSeverity> <{_SH}{severity}> .",
                  f"{node} <http://purl.org/dc/terms/source> <{_ITEM}{record}> ."]
    return gzip.compress(("\n".join(lines) + "\n").encode("utf-8"))


def _inputs(tmp_path: Path, new_ddbedm: list[str], kept: dict[str, int],
            before: list[tuple[str, str, str]], after: list[tuple[str, str, str]]) -> list[str]:
    (tmp_path / "base.nq").write_text("\n".join(_BASE_DDBEDM + _OTHER) + "\n", encoding="utf-8")
    (tmp_path / "new.nq").write_text("\n".join(new_ddbedm + _OTHER) + "\n", encoding="utf-8")
    (tmp_path / "new-stats.json").write_text(json.dumps({"ddbedm_text_with_resource": kept}), encoding="utf-8")
    (tmp_path / "bounds.csv").write_text(
        "sector,sector_label,class,property,n_with_resource,n_own_text_certain\n"
        ",All,ProvidedCHO,creator,3,1\n,All,ProvidedCHO,dcType,1,1\n2,Library,ProvidedCHO,creator,99,99\n",
        encoding="utf-8")
    (tmp_path / "before.ttl.gz").write_bytes(_report(before))
    (tmp_path / "after.ttl.gz").write_bytes(_report(after))
    return ["--base-nq", str(tmp_path / "base.nq"), "--new-nq", str(tmp_path / "new.nq"),
            "--new-stats", str(tmp_path / "new-stats.json"), "--bounds-csv", str(tmp_path / "bounds.csv"),
            "--base-report", str(tmp_path / "before.ttl.gz"), "--new-report", str(tmp_path / "after.ttl.gz"),
            "--expect-before", "2", "--expect-after", "1", "--base-label", "base", "--new-label", "new",
            "--out", str(tmp_path / "oracle.csv")]


_BEFORE = [("DDBEDM-14", "Warning", "R1"), ("DDBEDM-14", "Warning", "R2"), ("DDBEDM-14-concept", "Info", "R3")]
_AFTER = [("DDBEDM-14", "Warning", "R1"), ("DDBEDM-14-concept", "Info", "R3"), ("DDBEDM-14-concept", "Info", "R4")]


def _bad(path: Path) -> set[str]:
    with open(path, encoding="utf-8", newline="") as f:
        return {row["measure"] for row in csv.DictReader(f) if row["match"] == "no"}


def test_expected_change_gives_no_mismatch(tmp_path: Path) -> None:
    new = [_BASE_DDBEDM[0], _ADDED[0], _BASE_DDBEDM[1], _ADDED[1]]
    args = _inputs(tmp_path, new, {"ProvidedCHO.creator": 1, "ProvidedCHO.dcType": 1}, _BEFORE, _AFTER)
    assert oracle.main(args) == 0
    assert _bad(tmp_path / "oracle.csv") == set()


def test_lost_base_line_and_iri_addition_are_mismatches(tmp_path: Path) -> None:
    new = [_BASE_DDBEDM[0], _ADDED[0], f"<{_ITEM}A> <{_DC}type> <http://d-nb.info/gnd/3> <{_G}ddbedm> ."]
    args = _inputs(tmp_path, new, {"ProvidedCHO.creator": 1, "ProvidedCHO.dcType": 1}, _BEFORE, _AFTER)
    assert oracle.main(args) == 1
    assert _bad(tmp_path / "oracle.csv") == {"base_lines_kept_in_order", "added_literals", "lines"}


def test_counter_outside_bounds_or_unlisted_key_is_a_mismatch(tmp_path: Path) -> None:
    new = [_BASE_DDBEDM[0], _ADDED[0], _BASE_DDBEDM[1], _ADDED[1]]
    args = _inputs(tmp_path, new, {"ProvidedCHO.creator": 4, "Event.hasType": 1}, _BEFORE, _AFTER)
    assert oracle.main(args) == 1
    bad = _bad(tmp_path / "oracle.csv")
    assert {"ddbedm_text_with_resource ProvidedCHO.creator", "ddbedm_text_with_resource Event.hasType",
            "ddbedm_text_with_resource ProvidedCHO.dcType"} <= bad


def test_new_agent_case_record_is_a_mismatch(tmp_path: Path) -> None:
    new = [_BASE_DDBEDM[0], _ADDED[0], _BASE_DDBEDM[1], _ADDED[1]]
    after = [("DDBEDM-14", "Warning", "R9")]
    args = _inputs(tmp_path, new, {"ProvidedCHO.creator": 1, "ProvidedCHO.dcType": 1}, _BEFORE, after)
    assert oracle.main(args) == 1
    assert _bad(tmp_path / "oracle.csv") == {"ddbedm14_agent_records_new", "ddbedm14_agent_records_passing"}


def test_changed_mocho_line_is_a_mismatch(tmp_path: Path) -> None:
    args = _inputs(tmp_path, [_BASE_DDBEDM[0], _ADDED[0], _BASE_DDBEDM[1], _ADDED[1]],
                   {"ProvidedCHO.creator": 1, "ProvidedCHO.dcType": 1}, _BEFORE, _AFTER)
    new_nq = tmp_path / "new.nq"
    new_nq.write_text(new_nq.read_text(encoding="utf-8").replace("<urn:C>", "<urn:D>"), encoding="utf-8")
    assert oracle.main(args) == 1
    assert _bad(tmp_path / "oracle.csv") == {"sha256_16_ordered"}


def test_agent_case_reads_only_warnings_of_the_agent_shape(tmp_path: Path) -> None:
    path = tmp_path / "r.ttl.gz"
    path.write_bytes(_report(_BEFORE + [("DDBEDM-14", "Info", "R5"), ("CORTEX-07", "Warning", "R6")]))
    assert oracle.agent_case_records(path) == {f"<{_ITEM}R1>", f"<{_ITEM}R2>"}


def test_existing_output_is_kept_without_force(tmp_path: Path) -> None:
    args = _inputs(tmp_path, _BASE_DDBEDM, {}, [], [])
    (tmp_path / "oracle.csv").write_text("keep\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        oracle.main(args)
    assert exc.value.code == 1
    assert (tmp_path / "oracle.csv").read_text(encoding="utf-8") == "keep\n"


def test_missing_input_and_usage_errors(tmp_path: Path) -> None:
    args = _inputs(tmp_path, _BASE_DDBEDM, {}, [], [])
    (tmp_path / "after.ttl.gz").unlink()
    with pytest.raises(SystemExit) as exc:
        oracle.main(args)
    assert exc.value.code == 1
    with pytest.raises(SystemExit) as usage:
        oracle.main(["--base-nq", "x.nq"])
    assert usage.value.code == 2


def test_malformed_line_raises() -> None:
    with pytest.raises(ValueError):
        oracle.graph_digests(["<urn:a> <urn:p> <urn:b>"])
