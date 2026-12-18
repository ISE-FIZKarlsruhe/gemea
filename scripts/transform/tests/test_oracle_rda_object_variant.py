"""Tests for tools/oracle_rda_object_variant.py (sprint-01 draft 28 oracle)."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from transform.tools import oracle_rda_object_variant as oracle

G = "https://gemea.ise.fiz-karlsruhe.de/graph/"
S = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "A" * 32 + ">"
M = "http://rdaregistry.info/Elements/m/"
DDB = f"<urn:a> <http://x/p> <urn:b> <{G}ddbedm> .\n"
PROV = f"<urn:a> <http://x/q> <urn:b> <{G}prov> .\n"
PART = f"{S} <{M}P30020> <http://www.deutsche-digitale-bibliothek.de/item/{'D' * 32}> <{G}mocho> .\n"
PART_V = PART.replace(f"<{M}P30020>", f"<{M}object/P30020>")
TITLE = f'{S} <{M}P30134> "Faust" <{G}mocho> .\n'
ROLE = f"{S} <{M}object/P30083> <https://d-nb.info/gnd/1> <{G}mocho> .\n"
BASE = [DDB, PART, TITLE, ROLE, PROV]


def _stats(counter: int | None, conflict: int) -> dict[str, Any]:
    dispatch: dict[str, Any] = {"dc_agent_iri_rerouted": 5, "gnd_scheme_duplicate_dropped": 0,
                                "gnd_scheme_rewritten": 1}
    if counter is not None:
        dispatch["rda_object_variant"] = counter
    return {"run": {}, "dispatch": dispatch, "records": {"agent_roles": {"pairs_role_wins_conflict": conflict}}}


def _run(tmp_path: Path, new: list[str], new_stats: dict[str, Any]) -> tuple[int, list[dict[str, str]]]:
    (tmp_path / "b.nq").write_text("".join(BASE), encoding="utf-8")
    (tmp_path / "n.nq").write_text("".join(new), encoding="utf-8")
    (tmp_path / "b.json").write_text(json.dumps(_stats(None, 175)), encoding="utf-8")
    (tmp_path / "n.json").write_text(json.dumps(new_stats), encoding="utf-8")
    out = tmp_path / "out.csv"
    code = oracle.main(["--base-nq", str(tmp_path / "b.nq"), "--new-nq", str(tmp_path / "n.nq"),
                        "--base-stats", str(tmp_path / "b.json"), "--new-stats", str(tmp_path / "n.json"),
                        "--conflict-min", "170", "--conflict-max", "175",
                        "--base-label", "b", "--new-label", "n", "--out", str(out), "--force"])
    with open(out, newline="", encoding="utf-8") as fh:
        return code, list(csv.DictReader(fh))


def _bad(rows: list[dict[str, str]]) -> set[str]:
    return {f"{r['measure']}|{r['scope']}" for r in rows if r["match"] == "no"}


def test_expected_change_passes(tmp_path: Path) -> None:
    code, rows = _run(tmp_path, [DDB, TITLE, PART_V, ROLE, PROV], _stats(1, 172))
    assert code == 0, _bad(rows)
    (variant,) = [r for r in rows if r["scope"] == f"{M}object/P30020 (iri)"]
    assert (variant["b"], variant["n"], variant["expected"]) == ("0", "1", "1")


def test_a_kept_canonical_iri_line_fails(tmp_path: Path) -> None:
    code, rows = _run(tmp_path, [DDB, PART, TITLE, ROLE, PROV], _stats(0, 175))
    assert code == 1
    assert "rda_canonical_with_iri_object|graph/mocho" in _bad(rows)


def test_a_literal_rewritten_to_a_variant_fails(tmp_path: Path) -> None:
    title_v = TITLE.replace(f"<{M}P30134>", f"<{M}object/P30134>")
    code, rows = _run(tmp_path, [DDB, PART_V, title_v, ROLE, PROV], _stats(2, 175))
    assert code == 1
    assert "mocho_multiset_after_mapping|graph/mocho" in _bad(rows)


def test_counter_and_conflict_range_are_checked(tmp_path: Path) -> None:
    code, rows = _run(tmp_path, [DDB, PART_V, TITLE, ROLE, PROV], _stats(2, 169))
    assert code == 1
    assert _bad(rows) == {"dispatch.rda_object_variant|lines rewritten",
                          "stats|records/agent_roles/pairs_role_wins_conflict"}


def test_a_ddbedm_change_fails(tmp_path: Path) -> None:
    code, rows = _run(tmp_path, [DDB.replace("urn:b", "urn:c"), PART_V, TITLE, ROLE, PROV], _stats(1, 175))
    assert code == 1
    assert f"sha256_ordered|<{G}ddbedm>" in _bad(rows)
