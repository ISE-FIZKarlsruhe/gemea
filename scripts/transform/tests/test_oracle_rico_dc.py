"""Tests for tools/oracle_rico_dc.py (sprint-01 draft 32 oracle)."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from transform.tools import oracle_rico_dc as oracle

G = "https://gemea.ise.fiz-karlsruhe.de/graph/"
S = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "A" * 32 + ">"
DDB = f"<urn:a> <http://x/p> <urn:b> <{G}ddbedm> .\n"
PROV = f"<urn:a> <http://x/q> <urn:b> <{G}prov> .\n"
TITLE = f'{S} {oracle.DC_TITLE} "Brief" <{G}mocho> .\n'
OLD_TITLE = f'{S} {oracle.TITLE_OLD} "Brief" <{G}mocho> .\n'
OLD_ID = f'{S} {oracle.IDENT_OLD} "Rep. 1" <{G}mocho> .\n'
NEW_ID = f'{S} {oracle.DC_IDENT} "Rep. 1" <{G}mocho> .\n'
OLD_ID_IRI = f"{S} {oracle.IDENT_OLD} <https://example.org/1> <{G}mocho> .\n"
NEW_ID_IRI = f"{S} {oracle.DC_IDENT} <https://example.org/1> <{G}mocho> .\n"
BASE = [DDB, TITLE, OLD_TITLE, OLD_ID, OLD_ID_IRI, PROV]


def _run(tmp_path: Path, new: list[str]) -> tuple[int, list[dict[str, str]]]:
    (tmp_path / "b.nq").write_text("".join(BASE), encoding="utf-8")
    (tmp_path / "n.nq").write_text("".join(new), encoding="utf-8")
    out = tmp_path / "out.csv"
    code = oracle.main(["--base-nq", str(tmp_path / "b.nq"), "--new-nq", str(tmp_path / "n.nq"),
                        "--base-label", "b", "--new-label", "n", "--out", str(out), "--force"])
    with open(out, newline="", encoding="utf-8") as fh:
        return code, list(csv.DictReader(fh))


def test_mapped_change_in_any_order_passes(tmp_path: Path) -> None:
    code, rows = _run(tmp_path, [DDB, NEW_ID_IRI, TITLE, NEW_ID, PROV])
    assert code == 0
    assert not [r for r in rows if r["match"] == "no"]


def test_a_kept_title_line_fails(tmp_path: Path) -> None:
    code, rows = _run(tmp_path, [DDB, TITLE, OLD_TITLE, NEW_ID, NEW_ID_IRI, PROV])
    assert code == 1
    assert {r["measure"] for r in rows if r["match"] == "no"} >= {"pred_lines", "mocho_multiset_after_mapping"}


def test_a_changed_identifier_object_fails(tmp_path: Path) -> None:
    code, rows = _run(tmp_path, [DDB, TITLE, NEW_ID.replace("Rep. 1", "Rep. 2"), NEW_ID_IRI, PROV])
    assert code == 1
    assert [r["measure"] for r in rows if r["match"] == "no"] == ["mocho_multiset_after_mapping"]


def test_a_ddbedm_change_fails(tmp_path: Path) -> None:
    code, rows = _run(tmp_path, [DDB.replace("urn:b", "urn:c"), TITLE, NEW_ID, NEW_ID_IRI, PROV])
    assert code == 1
    assert ("sha256_ordered", f"<{G}ddbedm>") in {(r["measure"], r["scope"]) for r in rows if r["match"] == "no"}


def test_refuses_to_overwrite(tmp_path: Path) -> None:
    out = tmp_path / "out.csv"
    out.write_text("keep", encoding="utf-8")
    (tmp_path / "b.nq").write_text("".join(BASE), encoding="utf-8")
    assert oracle.main(["--base-nq", str(tmp_path / "b.nq"), "--new-nq", str(tmp_path / "b.nq"),
                        "--base-label", "b", "--new-label", "n", "--out", str(out)]) == 1
    assert out.read_text(encoding="utf-8") == "keep"
