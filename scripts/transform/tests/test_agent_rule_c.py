"""Tests for draft 34 amendment 3 (gemea #37): rule C, then the narrow rule (spec 34-20261216 §I.4, tests 1–16).

Synthetic records shaped like the spec's examples (Electrola, LI67N3, MY4DAFKL, 2IZ7S7B4). Unit tests pass the
corpus agent set as a frozenset of check-digit target keys; the CLI tests write a DuckDB agent_labels table.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_agent_resolution import (  # type: ignore[import-not-found]
    DC_CONTRIB,
    DC_CREATOR,
    DCT_CONTRIB,
    DCT_CREATOR,
    _agent,
    _cho_lines,
    _node_lines,
    _record,
)
from test_transform import _fixture_configs  # type: ignore[import-not-found]

from transform import agent_resolution
from transform.agent_resolution import AgentLinks, record_agent_values, rule_c
from transform.constants import MOCHO_AGENT, RDF_TYPE, RDFS_LABEL
from transform.loaders import load_agent_uris
from transform.transform import transform_record

ELECTROLA = "http://d-nb.info/gnd/7784531-6"
ELECTROLA_NT = "<https://d-nb.info/gnd/7784531-6>"
GOETHE = "http://d-nb.info/gnd/118540238"
GOETHE_NT = "<https://d-nb.info/gnd/118540238>"
WORK = "http://d-nb.info/gnd/4441165-0"
UNI = "http://d-nb.info/gnd/35074-6"
UNI_KEY = "https://d-nb.info/gnd/35074-6"
NEUMANN = "Neumann, Johann Georg"
UNI_NAME = "Goethe-Universität Frankfurt am Main"
URIS: frozenset[str] = frozenset({UNI_KEY})   # the corpus set: the university is an agent, the Work is not


def _pred(record: dict[str, Any], links: AgentLinks | None = None,
          uris: frozenset[str] | None = URIS) -> tuple[Any, Any, Any]:
    mc, ht, at, cpa, lido = _fixture_configs()
    streams, werk, _, pred = transform_record(record, None, mc, ht, at, cpa, lido, agent_links=links,
                                              agent_uris=uris)
    return streams, werk, pred


def _objects(lines: list[str], pred: str) -> list[str]:
    return [line.split()[2] for line in _cho_lines(lines, pred)]


def _labels(lines: list[str], iri_nt: str) -> list[str]:
    return sorted(l.split(" ", 2)[2].rsplit(" ", 2)[0] for l in _node_lines(lines, iri_nt[1:-1]) if RDFS_LABEL in l)


# ── Rule C ─────────────────────────────────────────────────────────────────────────────────────────────────

def test_1_rule_c_takes_the_iri_of_another_property_before_the_agent_match() -> None:
    record = _record({"creator": {"$": "Electrola"}, "dcPublisher": {"resource": ELECTROLA, "$": "Electrola"}},
                     agents=[_agent("http://d-nb.info/gnd/999", "Electrola")])
    streams, _, pred = _pred(record)
    assert _objects(streams["mocho"], DCT_CREATOR) == [ELECTROLA_NT]
    assert _labels(streams["mocho"], ELECTROLA_NT) == ['"Electrola"']
    label = pred["agent_label"]
    assert label["record_match_creator_exact"] == 1
    assert label["match_creator_exact"] == 0 and label["miss_creator"] == 0   # no draft 34 candidate consulted


def test_1a_and_5_rule_c_target_already_on_the_property_is_a_duplicate() -> None:
    record = _record({"creator": [{"$": "Electrola"}, {"resource": ELECTROLA, "$": "Electrola"}]},
                     agents=[_agent(ELECTROLA, "Electrola")])
    streams, _, pred = _pred(record)
    mocho = streams["mocho"]
    assert _objects(mocho, DCT_CREATOR) == [ELECTROLA_NT]
    assert not _cho_lines(mocho, DC_CREATOR)   # the "Electrola" literal goes
    assert len([l for l in _node_lines(mocho, ELECTROLA_NT[1:-1]) if RDF_TYPE in l and MOCHO_AGENT in l]) == 1
    assert pred["agent_resolution"]["agent_resolved_duplicate"] == 1


def test_1b_rule_c_node_label_is_the_records_agent_and_delivered_labels_stay() -> None:
    cho = {"creator": {"resource": GOETHE, "$": "Goethe, Johann Wolfgang von"},
           "contributor": {"$": "Goethe, Johann Wolfgang von", "lang": "zxx"}}
    agents = [{"about": GOETHE, "prefLabel": [{"$": "Johann Wolfgang von Goethe", "lang": "de"}]}]
    with_c, _, pred = _pred(_record(cho, sector=2, mt="mt003", agents=agents))
    without, _, _ = _pred(_record({"creator": cho["creator"]}, sector=2, mt="mt003", agents=agents))
    assert _objects(with_c["mocho"], DCT_CONTRIB) == [GOETHE_NT]
    assert _labels(with_c["mocho"], GOETHE_NT) == _labels(without["mocho"], GOETHE_NT) == [
        '"Johann Wolfgang von Goethe"@de']
    assert pred["agent_label"]["record_match_contributor_exact"] == 1


def test_1c_first_value_carrying_the_target_wins() -> None:
    cho = {"creator": {"resource": "http://d-nb.info/gnd/5", "$": "Muster, Max"},
           "dcPublisher": {"resource": "https://d-nb.info/gnd/5/", "$": "Max Muster"}}
    outcome, about, label, step = rule_c("MAX MUSTER", record_agent_values(cho), {})
    assert (outcome, about, label, step) == ("match", "http://d-nb.info/gnd/5", "Muster, Max", "comma_order")


def test_2_rule_c_matches_at_comma_order_and_at_value_nb_on_both_sides() -> None:
    values = record_agent_values({"creator": [{"resource": GOETHE, "$": "Johann Wolfgang von Goethe"},
                                              {"resource": "http://d-nb.info/gnd/11745169X",
                                               "$": "Trötschel, Elfride (Hrsg.)"}]})
    assert rule_c("Goethe, Johann Wolfgang von", values, {})[::3] == ("match", "comma_order")
    assert rule_c("Elfride Trötschel (Herstellung)", values, {})[::3] == ("match", "value_nb")


def test_3_rule_c_tie_is_a_literal_and_skips_the_link_table() -> None:
    links = AgentLinks(labels={"Electrola": ("http://d-nb.info/gnd/3", "gnd_number")},
                       forms=frozenset({"gnd_number", "gnd_hyphen"}))
    record = _record({"creator": [{"$": "Electrola"}, {"resource": ELECTROLA, "$": "Electrola"}],
                      "dcPublisher": {"resource": "http://d-nb.info/gnd/4", "$": "Electrola"}})
    streams, _, pred = _pred(record, links)
    assert pred["agent_label"]["record_tie_creator"] == 1
    assert _cho_lines(streams["mocho"], DC_CREATOR)
    assert not any(v for k, v in pred["agent_resolution"].items() if k.startswith("agent_link_"))
    assert rule_c("X", record_agent_values({"creator": {"resource": f"{GOETHE} {ELECTROLA}", "$": "X"}}), {})[0] == "tie"


def test_4_a_bare_prefix_on_the_other_value_gives_no_target() -> None:
    record = _record({"creator": [{"$": "Goethe"}, {"resource": "http://d-nb.info/gnd/", "$": "Goethe"}]},
                     agents=[_agent(GOETHE, "Goethe")])
    _, _, pred = _pred(record)
    assert pred["agent_label"]["match_creator_exact"] == 2   # the bare-prefix value is name-only too
    assert not any(v for k, v in pred["agent_label"].items() if k.startswith("record_"))


def test_6_li67n3_shape_rule_c_gives_the_person_and_the_work_is_never_linked() -> None:
    work = "http://d-nb.info/gnd/4442289-1"
    person = "http://d-nb.info/gnd/118594044"
    record = _record({"creator": [{"$": "Philostratus, Flavius"}, {"resource": person, "$": "Philostratus, Flavius"}],
                      "dcSubject": {"resource": work}},
                     agents=[_agent(work, "Philostratus, Flavius"), _agent(person, "Flavius Philostratus")])
    streams, _, _ = _pred(record)
    assert _objects(streams["mocho"], DCT_CREATOR) == ["<https://d-nb.info/gnd/118594044>"]
    assert not [l for l in streams["mocho"] if "4442289-1" in l and "graph/mocho" in l and "subject" not in l]


# ── Narrow rule ────────────────────────────────────────────────────────────────────────────────────────────

def _my4dafkl() -> dict[str, Any]:
    record: dict[str, Any] = _record({"creator": {"$": NEUMANN, "lang": "zxx"}, "dcSubject": {"resource": WORK}},
                   agents=[_agent(WORK, NEUMANN)])
    return record


def _2iz7s7b4() -> dict[str, Any]:
    record: dict[str, Any] = _record({"contributor": {"$": UNI_NAME, "lang": "zxx"}, "dcSubject": {"resource": UNI}},
                   sector=2, mt="mt003", agents=[_agent(UNI, UNI_NAME)])
    return record


def test_7_my4dafkl_shape_work_not_in_the_set_is_dropped() -> None:
    streams, _, pred = _pred(_my4dafkl())
    assert not _objects(streams["mocho"], DCT_CREATOR) and _cho_lines(streams["mocho"], DC_CREATOR)
    label = pred["agent_label"]
    assert (label["subject_only_dropped"], label["subject_only_changed_creator"]) == (1, 1)


def test_8_2iz7s7b4_shape_university_in_the_set_is_kept() -> None:
    streams, _, pred = _pred(_2iz7s7b4())
    assert _objects(streams["mocho"], DCT_CONTRIB) == ["<https://d-nb.info/gnd/35074-6>"]
    assert not _cho_lines(streams["mocho"], DC_CONTRIB)
    label = pred["agent_label"]
    assert (label["subject_only_kept"], label["subject_only_changed_contributor"]) == (1, 0)
    assert label["match_contributor_exact"] == 1


@pytest.mark.parametrize("about", ["http://d-nb.info/gnd/119424304",
                                   "http://www.deutsche-digitale-bibliothek.de/organization/" + "C4" * 16])
def test_9_and_10_subject_only_person_and_ddb_organisation_are_kept(about: str) -> None:
    record = _record({"creator": {"$": NEUMANN}, "dcSubject": {"resource": about}}, agents=[_agent(about, NEUMANN)])
    _, _, pred = _pred(record)
    assert pred["agent_label"]["match_creator_exact"] == 1 and pred["agent_label"]["subject_only_kept"] == 1


def _agent_set(tmp_path: Path, *uris: str, table: bool = True) -> Path:
    duckdb = pytest.importorskip("duckdb")
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / "agent_labels.duckdb"
    con = duckdb.connect(str(path))
    if table:
        con.execute("CREATE TABLE agent_labels (uri VARCHAR PRIMARY KEY, label VARCHAR)")
        for uri in uris:
            con.execute("INSERT INTO agent_labels VALUES (?, 'x')", [uri])
    con.close()
    return path


def test_11_and_13a_the_set_holds_https_check_digit_keys_of_every_iri_part(tmp_path: Path) -> None:
    path = _agent_set(tmp_path, UNI, "http://d-nb.info/gnd/1-2 http://d-nb.info/gnd/3-4/", GOETHE,
                      "http://www.deutsche-digitale-bibliothek.de/organization/" + "C4" * 16)
    keys, rows = load_agent_uris(path)
    assert rows == 4
    assert keys == {UNI_KEY, "https://d-nb.info/gnd/1-2", "https://d-nb.info/gnd/3-4"}


def test_12_without_agent_uris_nothing_is_dropped_and_rule_c_runs() -> None:
    streams, _, pred = _pred(_my4dafkl(), uris=None)
    assert _objects(streams["mocho"], DCT_CREATOR) == ["<https://d-nb.info/gnd/4441165-0>"]
    assert pred["agent_label"]["subject_only_dropped"] == 0 and pred["agent_label"]["subject_only_kept"] == 0
    record = _record({"creator": {"$": "Electrola"}, "dcPublisher": {"resource": ELECTROLA, "$": "Electrola"}})
    assert _pred(record, uris=None)[2]["agent_label"]["record_match_creator_exact"] == 1


def test_14_rule_c_contributor_counts_as_matched_in_the_event_counters() -> None:
    record = _record({"creator": {"resource": GOETHE, "$": "Goethe"}, "contributor": {"$": "Goethe"}},
                     sector=2, mt="mt003", agents=[_agent(GOETHE, "Goethe")])
    _, _, pred = _pred(record)
    assert sum(v for k, v in pred["contributor_event"].items() if k.endswith("_matched")) == 1


def _without_amendment_3(monkeypatch: pytest.MonkeyPatch) -> None:
    """Rule C always misses and the narrow rule drops nothing: draft 34 as at lockstep."""
    original = agent_resolution.split_candidates

    def all_kept(cho: dict[str, Any], rdf: dict[str, Any],
                 uris: frozenset[str] | None) -> tuple[list[Any], list[Any], int]:
        kept, dropped, _ = original(cho, rdf, uris)
        return kept + dropped, [], 0

    monkeypatch.setattr(agent_resolution, "split_candidates", all_kept)
    monkeypatch.setattr(agent_resolution, "rule_c", lambda *_: ("miss", "", "", ""))


@pytest.mark.parametrize("make", [
    lambda: _record({"creator": {"$": "Electrola"}, "dcPublisher": {"resource": ELECTROLA, "$": "Electrola"}}),
    _my4dafkl,
    _2iz7s7b4,
])
def test_16_ddbedm_and_prov_identical_to_the_run_without_amendment(make: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    new, _, _ = _pred(make())
    _without_amendment_3(monkeypatch)
    old, _, _ = _pred(make())
    assert new["ddbedm"] == old["ddbedm"] and new["prov"] == old["prov"]


# ── CLI ────────────────────────────────────────────────────────────────────────────────────────────────────

def _cli(tmp_path: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    jsonl = tmp_path / "in.jsonl"
    jsonl.write_text(json.dumps(_my4dafkl()) + "\n" + json.dumps(_2iz7s7b4()).replace("A" * 32, "B" * 32) + "\n",
                     encoding="utf-8")
    return subprocess.run([sys.executable, "-m", "transform", "--jsonl", str(jsonl), "--outdir",
                           str(tmp_path / "out"), "--stats", "full", *extra],
                          cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, check=False)


def _log(tmp_path: Path) -> str:
    return next((tmp_path / "out").glob("*.log")).read_text(encoding="utf-8")


def test_12_cli_without_agent_uris_warns_once(tmp_path: Path) -> None:
    run = _cli(tmp_path)
    assert run.returncode == 0, run.stderr
    assert _log(tmp_path).count("--agent-uris not given: subject-only candidates are not checked") == 1


def test_13_cli_bad_agent_uris_exit_1_with_the_path(tmp_path: Path) -> None:
    for bad, expect in [(tmp_path / "nope.duckdb", "not found"),
                        (_agent_set(tmp_path / "a", table=False), "agent_labels missing"),
                        (_agent_set(tmp_path / "b"), "0 rows")]:
        run = _cli(tmp_path, "--agent-uris", str(bad))
        assert run.returncode == 1 and str(bad) in run.stderr and expect in run.stderr
        assert not (tmp_path / "out").exists() or not list((tmp_path / "out").glob("*.nq"))
    text = tmp_path / "text.duckdb"
    text.write_text("not a duckdb", encoding="utf-8")
    run = _cli(tmp_path, "--agent-uris", str(text))
    assert run.returncode == 1 and str(text) in run.stderr


def test_15_cli_counters_build_info_and_log_line(tmp_path: Path) -> None:
    uris = _agent_set(tmp_path / "s", UNI, GOETHE)
    run = _cli(tmp_path, "--agent-uris", str(uris))
    assert run.returncode == 0, run.stderr
    stats = json.loads(next((tmp_path / "out").glob("*-stats.json")).read_text(encoding="utf-8"))
    assert stats["agent_uris"] == {"path": str(uris), "rows": 2, "check_digit_keys": 1}
    label = stats["records"]["agent_label"]
    assert (label["subject_only_dropped"], label["subject_only_kept"]) == (1, 1)
    assert "record_match_creator_exact" in label and "record_tie_contributor" in label
    assert f"Loaded 2 corpus agent URIs (1 check-digit GND keys) from {uris}" in _log(tmp_path)


def test_merge_carries_agent_uris_and_agent_links_and_refuses_mixed_shards(tmp_path: Path) -> None:
    from transform.merge import _merge_stats
    block = {"path": "/x/agent_labels.duckdb", "rows": 2, "check_digit_keys": 1}
    links = {"path": "/x/links.duckdb", "forms": ["gnd_number"], "build_info": {}}
    paths = []
    for name, uris in (("a.json", block), ("b.json", block), ("c.json", {**block, "rows": 3})):
        path = tmp_path / name
        path.write_text(json.dumps({"run": {}, "records": {}, "agent_uris": uris, "agent_links": links}),
                        encoding="utf-8")
        paths.append(path)
    merged = _merge_stats(paths[:2])
    assert merged["agent_uris"] == block and merged["agent_links"] == links
    with pytest.raises(ValueError, match="agent_uris"):
        _merge_stats(paths)
