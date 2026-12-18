"""Tests for tools/oracle_subject_only.py (sprint-01 draft 34 amendment 1 oracle)."""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from transform.tools import oracle_subject_only as oracle

M = "https://gemea.ise.fiz-karlsruhe.de/mocho/"
G = "<https://gemea.ise.fiz-karlsruhe.de/graph/mocho>"
A, B = "A" * 32, "B" * 32
WORK = "<https://d-nb.info/gnd/4441165-0>"
LINK = f"<{M}{A}> <http://purl.org/dc/terms/creator> {WORK} {G} ."
NODE = f"{WORK} <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <https://w3id.org/mocho#Agent> {G} ."
LIT = f'<{M}{A}> <http://purl.org/dc/elements/1.1/creator> "Neumann, Johann Georg"@zxx {G} .'


def test_cho_lines_and_agent_nodes_go_to_the_record_whose_link_changed() -> None:
    per, rest = oracle.attribute([("removed", LINK), ("removed", NODE), ("added", LIT)])
    assert rest == []
    assert [k for k, _ in per[A]] == ["removed", "added", "removed"]


def test_an_agent_node_line_without_a_changed_link_is_unattributed() -> None:
    per, rest = oracle.attribute([("removed", NODE)])
    assert per == {} and rest == [("removed", NODE)]


def test_record_scoped_node_iri_belongs_to_its_record() -> None:
    per, _ = oracle.attribute([("added", f'<{M}{B}/event/1> <http://x/p> "y" {G} .')])
    assert list(per) == [B]


def test_mocho_diff_lists_removed_and_added_lines(tmp_path: Path) -> None:
    (tmp_path / "b").write_text(f"{LINK}\n{NODE}\n", encoding="utf-8")
    (tmp_path / "n").write_text(f"{LIT}\n", encoding="utf-8")
    assert sorted(oracle.mocho_diff(tmp_path / "b", tmp_path / "n")) == [
        ("added", LIT), ("removed", NODE), ("removed", LINK)]


def test_stats_rows_check_totals_and_bounds() -> None:
    base = {"records": {"agent_label": {"match_creator_exact": 3, "miss_creator": 1},
                        "contributor_event": {"contributor_event_none_matched": 1}}}
    new = {"records": {"agent_label": {"match_creator_exact": 2, "miss_creator": 2,
                                       "subject_only_dropped": 2, "subject_only_changed_creator": 1},
                       "contributor_event": {"contributor_event_none_matched": 1}}}
    per = {A: Counter({"subject_only_dropped": 2, "subject_only_changed_creator": 1})}
    rows = oracle.stats_rows(base, new, per)
    checks = {(r[0], r[1]): r for r in rows}
    assert checks[("stats_values_in_scope", "creator")][2:4] == [4, 4]
    assert checks[("stats_outcome_moves_le_2x_changed", "creator")][5] == "yes"
    assert checks[("stats_agent_label", "subject_only_dropped")][3:5] == [2, 2]
    assert checks[("stats_contributor_event_matched_drop", "sum *_matched")][5] == "yes"
    new["records"]["agent_label"]["miss_creator"] = 5   # more moves than the changed values allow
    checks = {(r[0], r[1]): r for r in oracle.stats_rows(base, new, per)}
    assert checks[("stats_outcome_moves_le_2x_changed", "creator")][5] == "no"


def test_node_lines_of_an_iri_linked_by_two_records_go_one_to_each() -> None:
    link_b = LINK.replace(A, B)
    per, rest = oracle.attribute([("removed", LINK), ("removed", NODE), ("removed", link_b), ("removed", NODE)])
    assert rest == []
    assert per[A] == [("removed", LINK), ("removed", NODE)] and per[B] == [("removed", link_b), ("removed", NODE)]
    _, rest = oracle.attribute([("removed", LINK), ("removed", NODE), ("removed", NODE)])
    assert rest == [("removed", NODE)]   # more node lines than records that lost the link
    _, rest = oracle.attribute([("added", LINK), ("removed", NODE)])
    assert rest == [("removed", NODE)]   # a removed node needs a removed link
