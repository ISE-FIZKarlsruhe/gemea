"""Tests for tools/oracle_rule_c.py (sprint-01 draft 34 amendment 3 oracle)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from transform.tools import oracle_rule_c as oracle

M = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "A" * 32 + ">"
G = "<https://gemea.ise.fiz-karlsruhe.de/graph/mocho>"
DCT = "<http://purl.org/dc/terms/creator>"
DC = "<http://purl.org/dc/elements/1.1/creator>"
WORK, PERSON, LABEL = "https://d-nb.info/gnd/4442289-1", "https://d-nb.info/gnd/118594044", "Philostratus, Flavius"


def _row(target_l: str, target_n: str, rule: str = "C") -> dict[str, str]:
    return {"obj_id": "A" * 32, "property": "creator", "name": LABEL, "target_L": target_l, "target_N": target_n,
            "rule_N": rule, "outcome_L": "match" if target_l else "miss", "outcome_N": "match" if target_n else "miss"}


def test_work_to_person_needs_the_removed_and_the_added_link() -> None:
    lines = [("removed", f"{M} {DCT} <{WORK}> {G} ."), ("added", f"{M} {DCT} <{PERSON}> {G} .")]
    assert oracle.check_value(_row(WORK, PERSON), lines, {f"<{PERSON}>"})[0]
    assert not oracle.check_value(_row(WORK, PERSON), lines[:1], set())[0]


def test_link_to_literal_and_duplicate_without_an_added_line() -> None:
    to_literal = [("removed", f"{M} {DCT} <{WORK}> {G} ."), ("added", f'{M} {DC} "{LABEL}"@zxx {G} .')]
    assert oracle.check_value(_row(WORK, "", "dropped_narrow"), to_literal, set())[0]
    duplicate = [("removed", f'{M} {DC} "{LABEL}" {G} .')]
    assert oracle.check_value(_row("", PERSON), duplicate, {f"<{PERSON}>"})[0]   # already on the property
    assert not oracle.check_value(_row("", PERSON), duplicate, set())[0]
    assert not oracle.check_value(_row("", PERSON), [], {f"<{PERSON}>"})[0]       # the literal must go


def test_node_iris_allowed_are_the_l_and_n_targets() -> None:
    assert oracle.node_iris_allowed([_row(WORK, PERSON), _row("", "")]) == {f"<{WORK}>", f"<{PERSON}>"}
