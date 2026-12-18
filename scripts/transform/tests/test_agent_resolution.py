"""Tests for draft 14 `agent link table` (gemea #18): agent resolution for graph/mocho.

Spec: sprint-01 draft 14, tests 1–17. Synthetic records shaped like the spec's examples
(LRSQCW, EFDRQ, RVCQRS, CT42354). Since draft 18, a participant resolved by rule B is written with its
graph/mocho agent IRI <GEMEA_BASE>agent/<id>, not urn:ddbedm:<id>.
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_transform import _fixture_configs  # type: ignore[import-not-found]

from transform.agent_resolution import (
    AGENT_RESOLUTION_KEYS,
    RESOLVED_KEY,
    AgentLinks,
    comma_order,
    link_key,
    match_agent_label,
    participant_key,
    resolve_agent_values,
)
from transform.constants import MOCHO_AGENT, RDF_TYPE, RDFS_LABEL
from transform.emitters import emit_creator_triples, rda_object_variant
from transform.transform import transform_record

M = "https://gemea.ise.fiz-karlsruhe.de/mocho/"
OBJ = "A" * 32
CHO = f"<{M}{OBJ}>"
BARE = "http://d-nb.info/gnd/"
EVENT, EVENT2 = "E" * 32, "F" * 32
PART, PART2 = "P" * 32, "Q" * 32
LIDO = "http://terminology.lido-schema.org/"
DCT_CREATOR = "<http://purl.org/dc/terms/creator>"
DCT_CONTRIB = "<http://purl.org/dc/terms/contributor>"
DCT_PUBLISHER = "<http://purl.org/dc/terms/publisher>"
DC_CREATOR = "<http://purl.org/dc/elements/1.1/creator>"
DC_CONTRIB = "<http://purl.org/dc/elements/1.1/contributor>"
DC_PUBLISHER = "<http://purl.org/dc/elements/1.1/publisher>"
HAS_CREATOR = "<https://w3id.org/mocho#hasCreator>"
RICO_HAS_CREATOR = "<https://www.ica.org/standards/RiC/ontology#hasCreator>"
# rdam:P30083 "has publisher agent", as its object variant for an IRI object (draft 28)
RDAM_P30083 = f"<{rda_object_variant('http://rdaregistry.info/Elements/m/P30083')}>"
WEINRAUCH = "https://d-nb.info/gnd/132366304"
LINKS = AgentLinks(
    labels={"Weinrauch, Johann Caspar": ("http://d-nb.info/gnd/132366304", "gnd_number"),
            "Mörike, Eduard": ("http://d-nb.info/gnd/4576140-1", "gnd_hyphen")},
    t4={"Goethe, Johann Wolfgang von"},
    forms=frozenset({"gnd_number", "ddb_org"}),
    build_info={"built_at": "2026-12-15T23:07:25", "rows_link_table": "2"},
)


def _record(cho: dict, sector: int = 7, mt: str = "mt002", agents: list | None = None,
            events: list | None = None, htype: str | None = None) -> dict:
    """One record; sector 7 + mt002 dispatches to mocho:Manifestation (row property dcterms:creator)."""
    full = {"about": f"http://www.deutsche-digitale-bibliothek.de/item/{OBJ}", **cho}
    if htype:
        full["hierarchyType"] = htype
    rdf: dict = {"ProvidedCHO": full,
                 "Concept": [{"about": f"http://ddb.vocnet.org/medientyp/{mt}"},
                             {"about": f"http://ddb.vocnet.org/sparte/sparte00{sector}"}]}
    if agents:
        rdf["Agent"] = agents
    if events:
        rdf["Event"] = events
    return {"edm": {"RDF": rdf}}


def _event(about: str = EVENT, participants: tuple[str, ...] = (PART,), lido: str = "lido00007") -> dict:
    return {"about": about, "hasType": {"resource": LIDO + lido},
            "P11_had_participant": [{"resource": p} for p in participants]}


def _agent(about: str, *labels: str) -> dict:
    return {"about": about, "prefLabel": [{"$": label} for label in labels]}


def _run(record: dict, links: AgentLinks | None = None):
    mc, ht, at, cpa, lido = _fixture_configs()
    streams, werk, _, pred = transform_record(record, None, mc, ht, at, cpa, lido, agent_links=links)
    return streams, werk, pred["agent_resolution"]


def _cho_lines(lines: list[str], pred: str) -> list[str]:
    return [line for line in lines if line.startswith(CHO + " " + pred + " ")]


def _node_lines(lines: list[str], iri: str) -> list[str]:
    return [line for line in lines if line.startswith(f"<{iri}> ")]


# ── Keys ─────────────────────────────────────────────────────────────────────────────────────────────────

def test_participant_key_drops_brackets_and_turns_last_first() -> None:
    assert participant_key("Ranft-Schinke, Dagmar (Herstellung) (Künstler/in)") == "dagmar ranft-schinke"
    assert participant_key("Dagmar  Ranft-Schinke") == "dagmar ranft-schinke"
    assert participant_key("(Herstellung)") == ""


def test_link_key_drops_brackets_but_keeps_case_and_order() -> None:
    assert link_key("Weinrauch, Johann Caspar (Herstellung) (Stecher)") == "Weinrauch, Johann Caspar"
    assert link_key("  Mörike,\tEduard [Hrsg.] ") == "Mörike, Eduard"


# ── B: bare prefix ───────────────────────────────────────────────────────────────────────────────────────

def _lrsqcw(name: str = "Ranft-Schinke, Dagmar (Herstellung) (Künstler/in)", key: str = "creator",
            participants: tuple[str, ...] = (PART,), agents: list | None = None, **kw) -> dict:
    return _record({key: {"resource": BARE, "$": name, "lang": "zxx"}, "hasMet": {"resource": EVENT}},
                   agents=agents if agents is not None else [_agent(PART, "Ranft-Schinke, Dagmar")],
                   events=[_event(participants=participants)], **kw)


def test_1_bare_prefix_takes_the_one_matching_participant() -> None:
    streams, _, ctr = _run(_lrsqcw())
    mocho = streams["mocho"]
    agent = f"{M}agent/{PART}"
    assert _cho_lines(mocho, DCT_CREATOR) == [f"{CHO} {DCT_CREATOR} <{agent}> {mocho[0].split()[-2]} ."]
    assert f'<{agent}> <{RDFS_LABEL}> "Ranft-Schinke, Dagmar"@zxx' in "\n".join(mocho)
    assert f"<{agent}> <{RDF_TYPE}> <{MOCHO_AGENT}>" in "\n".join(mocho)
    assert not any("<https://d-nb.info/gnd/>" in line or "<http://d-nb.info/gnd/>" in line for line in mocho)
    assert not _cho_lines(mocho, DC_CREATOR)
    assert ctr["agent_bare_prefix_dropped"] == 1 and ctr["agent_bare_prefix_event_matched"] == 1


def test_2_bare_prefix_without_participant_stays_a_literal_or_takes_the_table_iri() -> None:
    record = _record({"creator": {"resource": BARE, "$": "Weinrauch, Johann Caspar (Stecher)", "lang": "zxx"}})
    streams, _, ctr = _run(record)
    assert _cho_lines(streams["mocho"], DC_CREATOR) == [
        f'{CHO} {DC_CREATOR} "Weinrauch, Johann Caspar (Stecher)"@zxx {streams["mocho"][0].split()[-2]} .']
    assert ctr["agent_bare_prefix_kept_literal"] == 1
    streams, _, ctr = _run(record, LINKS)
    assert [line.split()[2] for line in _cho_lines(streams["mocho"], DCT_CREATOR)] == [f"<{WEINRAUCH}>"]
    assert not _cho_lines(streams["mocho"], DC_CREATOR)
    assert ctr["agent_link_resolved_creator_gnd_number"] == 1 and ctr["agent_bare_prefix_kept_literal"] == 0


def test_3_two_matching_participants_leave_a_literal() -> None:
    record = _lrsqcw(participants=(PART, PART2),
                     agents=[_agent(PART, "Ranft-Schinke, Dagmar"), _agent(PART2, "Dagmar Ranft-Schinke")])
    streams, _, ctr = _run(record)
    assert _cho_lines(streams["mocho"], DC_CREATOR)
    assert not _cho_lines(streams["mocho"], DCT_CREATOR)
    assert ctr["agent_bare_prefix_event_tie"] == 1 and ctr["agent_bare_prefix_kept_literal"] == 1


def test_4_contributor_participant_of_a_lido_event_takes_the_role_column() -> None:
    record = _record({"contributor": {"resource": BARE, "$": "Ranft-Schinke, Dagmar (Verlag)", "lang": "de"},
                      "hasMet": {"resource": EVENT}},
                     sector=2, mt="mt003", agents=[_agent(PART, "Ranft-Schinke, Dagmar")],
                     events=[_event(lido="lido00228")])
    streams, _, _ = _run(record)
    mocho = streams["mocho"]
    agent = f"{M}agent/{PART}"
    assert [line.split()[1] for line in mocho if line.startswith(CHO) and f"<{agent}>" in line] == [RDAM_P30083]
    assert not _cho_lines(mocho, DC_CONTRIB) and not _cho_lines(mocho, DCT_CONTRIB)
    labels = [line for line in _node_lines(mocho, agent) if RDFS_LABEL in line]
    assert len(labels) == 1 and '"Ranft-Schinke, Dagmar"@de' in labels[0]


def test_5_bare_prefix_next_to_a_real_gnd_id_keeps_the_id_only() -> None:
    streams, _, ctr = _run(_record({"creator": {"resource": f"{BARE} http://d-nb.info/gnd/118540238", "$": "Goethe"}}))
    assert [line.split()[2] for line in _cho_lines(streams["mocho"], DCT_CREATOR)] == [
        "<https://d-nb.info/gnd/118540238>"]
    assert ctr["agent_bare_prefix_other_iri"] == 1


def test_6_gnd_id_after_a_blank_is_repaired_not_split() -> None:
    streams, _, ctr = _run(_record({"creator": {"resource": "http://d-nb.info/gnd/ 122269071",
                                                "$": "Anna Dorothea Therbusch (1721 - 1782), Maler*in"}}, sector=6))
    mocho = streams["mocho"]
    assert [line.split()[2] for line in _cho_lines(mocho, DCT_CREATOR)] == ["<https://d-nb.info/gnd/122269071>"]
    assert not any("<https://d-nb.info/gnd/>" in line for line in mocho)
    assert not any("agent/122269071" in line or "urn:ddbedm:122269071" in line for line in mocho)
    assert ctr["agent_bare_prefix_dropped"] == 0


# ── A: link table ────────────────────────────────────────────────────────────────────────────────────────

def _efdrq(sector: int = 7, mt: str = "mt002", htype: str | None = None) -> dict:
    return _record({"creator": [{"$": "Weinrauch, Johann Caspar (Herstellung) (Stecher)", "lang": "zxx"},
                                {"$": "Weinrauch, Johann Caspar (Herstellung) (Zeichner)", "lang": "zxx"}]},
                   sector=sector, mt=mt, htype=htype)


def test_7_two_values_resolving_to_one_iri_give_one_line_and_one_node() -> None:
    streams, _, ctr = _run(_efdrq(), LINKS)
    mocho = streams["mocho"]
    assert [line.split()[2] for line in _cho_lines(mocho, DCT_CREATOR)] == [f"<{WEINRAUCH}>"]
    assert not _cho_lines(mocho, DC_CREATOR)
    node = _node_lines(mocho, WEINRAUCH)
    assert sorted(line.split()[1] for line in node) == [f"<{RDF_TYPE}>", f"<{RDFS_LABEL}>"]
    assert '"Weinrauch, Johann Caspar"@zxx' in node[[f"<{RDFS_LABEL}>" in l for l in node].index(True)]
    assert ctr["agent_link_resolved_creator_gnd_number"] == 2 and ctr["agent_resolved_duplicate"] == 1


def test_7_library_row_gets_has_creator_and_dcterms_creator_once_each() -> None:
    for uri in ("http://d-nb.info/gnd/132366304", "https://d-nb.info/gnd/132366304"):
        links = AgentLinks(labels={"Weinrauch, Johann Caspar": (uri, "gnd_number")}, forms=LINKS.forms)
        streams, _, _ = _run(_efdrq(sector=2, mt="mt003"), links)
        mocho = streams["mocho"]
        assert [line.split()[2] for line in _cho_lines(mocho, HAS_CREATOR)] == [f"<{WEINRAUCH}>"]
        assert [line.split()[2] for line in _cho_lines(mocho, DCT_CREATOR)] == [f"<{WEINRAUCH}>"]
        assert len([line for line in _node_lines(mocho, WEINRAUCH) if RDF_TYPE in line]) == 1
        assert not any("<http://d-nb.info/gnd/132366304>" in line for line in mocho)


def test_8_t4_label_stays_a_literal() -> None:
    streams, _, ctr = _run(_record({"creator": {"$": "Goethe, Johann Wolfgang von", "lang": "zxx"}}), LINKS)
    assert _cho_lines(streams["mocho"], DC_CREATOR) and not _cho_lines(streams["mocho"], DCT_CREATOR)
    assert ctr["agent_link_t4_kept_literal"] == 1


def test_9_without_agent_links_names_stay_literals_and_b_still_applies() -> None:
    streams, _, ctr = _run(_efdrq())
    assert len(_cho_lines(streams["mocho"], DC_CREATOR)) == 2
    assert sum(ctr[k] for k in AGENT_RESOLUTION_KEYS if k.startswith("agent_link")) == 0
    streams, _, ctr = _run(_lrsqcw())
    assert ctr["agent_bare_prefix_event_matched"] == 1


def test_10_and_17_ddbedm_and_prov_unchanged_by_resolution() -> None:
    for record in (_lrsqcw(), _efdrq()):
        with_links, _, _ = _run(record, LINKS)
        mc, ht, at, cpa, lido = _fixture_configs()
        plain, _, _, _ = transform_record(record, None, mc, ht, at, cpa, lido)
        assert with_links["ddbedm"] == plain["ddbedm"] and with_links["prov"] == plain["prov"]
    streams, _, _ = _run(_lrsqcw())
    assert any("<http://d-nb.info/gnd/>" in line for line in streams["ddbedm"])   # delivered value kept there


def test_11_werk_staging_gets_resolved_iris_and_no_bare_prefix() -> None:
    _, werk, _ = _run(_lrsqcw(sector=2, mt="mt003", htype="htype_021"))
    assert werk is not None
    assert werk["creator_uris"] == [f"{M}agent/{PART}"] and werk["creator_literals"] == []
    _, werk, _ = _run(_efdrq(sector=2, mt="mt003", htype="htype_021"), LINKS)
    assert werk["creator_uris"] == [WEINRAUCH] and werk["creator_literals"] == []


def test_12_form_not_loaded_stays_a_literal() -> None:
    streams, _, ctr = _run(_record({"contributor": {"$": "Mörike, Eduard", "lang": "de"}}), LINKS)
    assert _cho_lines(streams["mocho"], DC_CONTRIB)
    assert ctr["agent_link_form_skipped"] == 1
    hyphen = AgentLinks(labels=LINKS.labels, forms=frozenset({"gnd_hyphen"}))
    streams, _, ctr = _run(_record({"contributor": {"$": "Mörike, Eduard", "lang": "de"}}), hyphen)
    assert [line.split()[2] for line in _cho_lines(streams["mocho"], DCT_CONTRIB)] == [
        "<https://d-nb.info/gnd/4576140-1>"]
    assert ctr["agent_link_resolved_contributor_gnd_hyphen"] == 1


def test_13_dcpublisher_bare_prefix_takes_the_participant_with_a_node() -> None:
    streams, _, _ = _run(_lrsqcw(key="dcPublisher", name="Ranft-Schinke, Dagmar"))
    mocho = streams["mocho"]
    agent = f"{M}agent/{PART}"
    assert [line.split()[2] for line in _cho_lines(mocho, DCT_PUBLISHER)] == [f"<{agent}>"]
    assert len([line for line in _node_lines(mocho, agent) if RDF_TYPE in line]) == 1
    streams, _, ctr = _run(_lrsqcw(key="dcPublisher", name="Someone Else"))
    assert _cho_lines(streams["mocho"], DC_PUBLISHER) and not _cho_lines(streams["mocho"], DCT_PUBLISHER)
    assert ctr["agent_bare_prefix_kept_literal"] == 1


def test_14_resolved_value_on_work_and_rico_rows_gets_link_and_node() -> None:
    record = _lrsqcw()
    cho, agents = resolve_agent_values(record["edm"]["RDF"]["ProvidedCHO"], record["edm"]["RDF"], None, Counter())
    _, _, _, cpa, _ = _fixture_configs()
    lines = emit_creator_triples(CHO, cho["creator"], agents, "http://rdaregistry.info/Elements/c/C10001",
                                 cpa, "g")
    raw = f"<{M}agent/{PART}>"   # without the record's index the emitter mints the agent IRI by slot class
    assert any(" <http://rdaregistry.info/Elements/w/object/P10065> " in l and raw in l for l in lines)
    assert any(l.startswith(f"{raw} <{RDF_TYPE}>") for l in lines)
    streams, _, _ = _run(_lrsqcw(sector=1, mt="mt003", htype="htype_034"))
    agent = f"{M}agent/{PART}"
    assert [line.split()[2] for line in _cho_lines(streams["mocho"], RICO_HAS_CREATOR)] == [f"<{agent}>"]
    assert _node_lines(streams["mocho"], agent)


def test_15_bare_prefix_with_empty_name_writes_nothing() -> None:
    streams, _, ctr = _run(_record({"creator": {"resource": BARE}}))
    assert not _cho_lines(streams["mocho"], DC_CREATOR) and not _cho_lines(streams["mocho"], DCT_CREATOR)
    assert ctr["agent_bare_prefix_dropped"] == 1 and ctr["agent_bare_prefix_empty_name"] == 1


def test_16_participant_of_two_events_and_with_two_labels_resolves_once() -> None:
    record = _record({"creator": {"resource": BARE, "$": "Ranft-Schinke, Dagmar (Künstlerin)"},
                      "hasMet": [{"resource": EVENT}, {"resource": EVENT2}]},
                     agents=[_agent(PART, "D. R.-S.", "Ranft-Schinke, Dagmar")],
                     events=[_event(EVENT), _event(EVENT2)])
    streams, _, ctr = _run(record)
    assert [line.split()[2] for line in _cho_lines(streams["mocho"], DCT_CREATOR)] == [f"<{M}agent/{PART}>"]
    assert ctr["agent_bare_prefix_event_matched"] == 1


def test_resolved_value_is_marked_and_the_original_is_untouched() -> None:
    record = _lrsqcw()
    original = json.dumps(record, sort_keys=True)
    cho, agents = resolve_agent_values(record["edm"]["RDF"]["ProvidedCHO"], record["edm"]["RDF"], None, Counter())
    assert cho["creator"][0][RESOLVED_KEY] == {"label": "Ranft-Schinke, Dagmar", "iri": f"{M}agent/{PART}",
                                                 "via": "event"}
    assert set(agents) == {PART}
    assert json.dumps(record, sort_keys=True) == original


# ── 12: CLI ──────────────────────────────────────────────────────────────────────────────────────────────

def _cli(tmp_path: Path, *extra: str) -> subprocess.CompletedProcess:
    jsonl = tmp_path / "in.jsonl"
    jsonl.write_text(json.dumps(_efdrq()) + "\n", encoding="utf-8")
    return subprocess.run([sys.executable, "-m", "transform", "--jsonl", str(jsonl), "--outdir",
                           str(tmp_path / "out"), "--stats", "full", *extra],
                          cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, check=False)


def test_12_cli_missing_or_wrong_agent_links_exit_1_with_the_path(tmp_path: Path) -> None:
    duckdb = pytest.importorskip("duckdb")
    missing = tmp_path / "nope.duckdb"
    run = _cli(tmp_path, "--agent-links", str(missing))
    assert run.returncode == 1 and str(missing) in run.stderr
    other = tmp_path / "other.duckdb"
    duckdb.connect(str(other)).execute("CREATE TABLE x (a INT)").close()
    run = _cli(tmp_path, "--agent-links", str(other))
    assert run.returncode == 1 and "link_table" in run.stderr
    run = _cli(tmp_path, "--agent-links", str(other), "--agent-link-forms", "gnd_number,bogus")
    assert run.returncode == 1 and "bogus" in run.stderr


def test_12_cli_writes_build_info_and_counters_into_the_stats(tmp_path: Path) -> None:
    duckdb = pytest.importorskip("duckdb")
    table = tmp_path / "links.duckdb"
    con = duckdb.connect(str(table))
    con.execute("CREATE TABLE link_table (label VARCHAR, uri VARCHAR, uri_norm VARCHAR, uri_form VARCHAR)")
    con.execute("INSERT INTO link_table VALUES ('Weinrauch, Johann Caspar', 'http://d-nb.info/gnd/132366304', "
                "'http://d-nb.info/gnd/132366304', 'gnd_number')")
    con.execute("CREATE TABLE link_tiers (label VARCHAR, n_uris BIGINT, tier VARCHAR)")
    con.execute("CREATE TABLE build_info (key VARCHAR, value VARCHAR)")
    con.execute("INSERT INTO build_info VALUES ('built_at', '2026-12-15T23:07:25'), ('rows_link_table', '1')")
    con.close()
    run = _cli(tmp_path, "--agent-links", str(table))
    assert run.returncode == 0, run.stderr
    stats = json.loads(next((tmp_path / "out").glob("*-stats.json")).read_text(encoding="utf-8"))
    assert stats["agent_links"]["build_info"]["rows_link_table"] == "1"
    assert stats["agent_links"]["forms"] == ["ddb_org", "gnd_number"]
    assert stats["records"]["agent_resolution"]["agent_link_resolved_creator_gnd_number"] == 2
    nq = next((tmp_path / "out").glob("*.nq")).read_text(encoding="utf-8")
    assert f"<{WEINRAUCH}>" in nq


# ── Draft 34 `agent label name order` (gemea #37), spec 34-20261215 §C ─────────────────────────────────────

GOETHE = "http://d-nb.info/gnd/118540238"
LOCAL = "L" * 32
DCT_C = "<https://d-nb.info/gnd/118540238>"


def _run_label(record: dict, links: AgentLinks | None = None):
    mc, ht, at, cpa, lido = _fixture_configs()
    streams, werk, _, pred = transform_record(record, None, mc, ht, at, cpa, lido, agent_links=links)
    return streams, werk, pred["agent_label"]


def _objects(lines: list[str], pred: str) -> list[str]:
    return [line.split()[2] for line in _cho_lines(lines, pred)]


def test_34_1_cascade_units() -> None:
    goethe = [(GOETHE, GOETHE, [("Johann Wolfgang von Goethe", "")])]
    assert match_agent_label("Goethe, Johann Wolfgang von", goethe)[::3] == ("match", "comma_order")
    trotschel = [("http://d-nb.info/gnd/11745169X", "x", [("Elfride Trötschel", "")])]
    assert match_agent_label("Elfride Trötschel (Herstellung)", trotschel)[::3] == ("match", "value_nb")
    firm = [("http://d-nb.info/gnd/1064287743", "x", [("Christine Faust (Firma)", "")])]
    assert match_agent_label("Faust, Christine", firm)[0] == "miss"
    assert match_agent_label("  GOETHE,   johann wolfgang VON ", goethe)[::3] == ("match", "comma_order")
    assert match_agent_label("Johann Wolfgang von Goethe", goethe)[::3] == ("match", "exact")
    assert comma_order("Karl, August, Herzog") == "august, herzog karl"   # split at the first comma
    assert match_agent_label("(Herstellung)", goethe)[0] == "miss"


def test_34_2_record_local_exact_hit_does_not_block_the_gnd_agent() -> None:
    record = _record({"contributor": {"$": "Goethe, Johann Wolfgang von", "lang": "de"}}, sector=2, mt="mt003",
                     agents=[_agent(LOCAL, "Goethe, Johann Wolfgang von"),
                             _agent(GOETHE, "Johann Wolfgang von Goethe")])
    streams, _, ctr = _run_label(record)
    mocho = streams["mocho"]
    assert _objects(mocho, DCT_CONTRIB) == [DCT_C]
    assert not _cho_lines(mocho, DC_CONTRIB)
    assert len([l for l in _node_lines(mocho, DCT_C[1:-1]) if RDF_TYPE in l]) == 1
    assert ctr["match_contributor_comma_order"] == 1


def test_34_3_library_row_value_nb_gives_has_creator_and_dcterms_creator_and_no_literal() -> None:
    trotschel = "http://d-nb.info/gnd/11745169X"
    record = _record({"creator": {"$": "Elfride Trötschel (Herstellung)", "lang": "zxx"}}, sector=2, mt="mt003",
                     agents=[_agent(trotschel, "Elfride Trötschel")])
    streams, _, ctr = _run_label(record)
    mocho = streams["mocho"]
    iri = "<https://d-nb.info/gnd/11745169X>"
    assert _objects(mocho, HAS_CREATOR) == [iri] and _objects(mocho, DCT_CREATOR) == [iri]
    assert not _cho_lines(mocho, DC_CREATOR)
    labels = [l for l in _node_lines(mocho, iri[1:-1]) if RDFS_LABEL in l]
    assert len(labels) == 1 and '"Elfride Trötschel"@zxx' in labels[0]
    assert ctr["match_creator_value_nb"] == 1


def test_34_4_tie_keeps_the_literal_and_writes_no_iri() -> None:
    record = _record({"creator": {"$": "max muster"}},
                     agents=[_agent("http://d-nb.info/gnd/1", "Max Muster"), _agent("http://d-nb.info/gnd/2", "Muster, Max")])
    streams, _, ctr = _run_label(record)
    assert _cho_lines(streams["mocho"], DC_CREATOR) and not _cho_lines(streams["mocho"], DCT_CREATOR)
    assert ctr["tie_creator"] == 1


def test_34_5_exact_match_wins_over_a_looser_tie() -> None:
    record = _record({"contributor": {"$": "Philostratus, Flavius"}}, sector=2, mt="mt003",
                     agents=[_agent("http://d-nb.info/gnd/4442289-1", "Philostratus, Flavius"),
                             _agent("http://d-nb.info/gnd/118594044", "Flavius Philostratus")])
    streams, _, ctr = _run_label(record)
    assert _objects(streams["mocho"], DCT_CONTRIB) == ["<https://d-nb.info/gnd/4442289-1>"]
    assert ctr["match_contributor_exact"] == 1


def test_34_6_only_gnd_with_id_and_ddb_organisations_are_candidates() -> None:
    for about in (LOCAL, BARE, "http://deutsche-digitale-bibliothek.de/edm/event/X/agent/-1"):
        streams, _, ctr = _run_label(_record({"creator": {"$": "Cotta"}}, agents=[_agent(about, "Cotta")]))
        assert _cho_lines(streams["mocho"], DC_CREATOR) and ctr["miss_creator"] == 1
    org = "http://www.deutsche-digitale-bibliothek.de/organization/" + "A2" * 16
    streams, _, _ = _run_label(_record({"creator": {"$": "Cotta"}}, agents=[_agent(org, "Cotta")]))
    assert _objects(streams["mocho"], DCT_CREATOR) == [f"<{org}>"]


def test_34_7_and_15_one_target_in_several_forms_is_one_target() -> None:
    record = _record({"creator": {"$": "Goethe"}},
                     agents=[_agent(GOETHE, "Goethe"), _agent("https://d-nb.info/gnd/118540238/", "Goethe")])
    _, _, ctr = _run_label(record)
    assert ctr["match_creator_exact"] == 1
    org = "deutsche-digitale-bibliothek.de/organization/" + "B3" * 16
    record = _record({"creator": {"$": "Archiv"}},
                     agents=[_agent(f"http://www.{org}", "Archiv"), _agent(f"https://www.{org}", "Archiv")])
    _, _, ctr = _run_label(record)
    assert ctr["match_creator_exact"] == 1


def test_34_8_matched_iri_already_delivered_gives_one_line_and_one_node() -> None:
    record = _record({"creator": [{"resource": GOETHE, "$": "Goethe"}, {"$": "Goethe, Johann Wolfgang von"}]},
                     agents=[_agent(GOETHE, "Johann Wolfgang von Goethe")])
    streams, _, _ = _run_label(record)
    assert _objects(streams["mocho"], DCT_CREATOR) == [DCT_C]
    assert len([l for l in _node_lines(streams["mocho"], DCT_C[1:-1]) if RDF_TYPE in l]) == 1


def test_34_9_and_17_a_value_with_its_own_iri_gets_no_label_match() -> None:
    own = "http://d-nb.info/gnd/999"
    record = _record({"creator": {"resource": own, "$": "Goethe"}}, agents=[_agent(GOETHE, "Goethe")])
    streams, _, ctr = _run_label(record)
    assert _objects(streams["mocho"], DCT_CREATOR) == ["<https://d-nb.info/gnd/999>"]
    assert sum(ctr.values()) == 0


def test_34_10_werk_staging_gets_the_matched_iri() -> None:
    record = _record({"creator": {"$": "Goethe, Johann Wolfgang von"}}, sector=2, mt="mt003", htype="htype_021",
                     agents=[_agent(GOETHE, "Johann Wolfgang von Goethe")])
    _, werk, _ = _run_label(record)
    assert werk["creator_uris"] == ["https://d-nb.info/gnd/118540238"] and werk["creator_literals"] == []


def test_34_11_a_tie_skips_the_link_table_a_miss_reaches_it() -> None:
    links = AgentLinks(labels={"max muster": ("http://d-nb.info/gnd/3", "gnd_number"),
                               "Nobody Here": ("http://d-nb.info/gnd/4", "gnd_number")}, forms=LINKS.forms)
    agents = [_agent("http://d-nb.info/gnd/1", "Max Muster"), _agent("http://d-nb.info/gnd/2", "Muster, Max")]
    streams, _, _ = _run_label(_record({"creator": [{"$": "max muster"}, {"$": "Nobody Here"}]}, agents=agents), links)
    assert _objects(streams["mocho"], DCT_CREATOR) == ["<https://d-nb.info/gnd/4>"]


def test_34_12_counters_and_ddbedm_prov_unchanged() -> None:
    record = _record({"creator": [{"$": "Goethe, Johann Wolfgang von"}, {"$": "Unknown"}]},
                     agents=[_agent(GOETHE, "Johann Wolfgang von Goethe")])
    streams, _, ctr = _run_label(record)
    assert ctr["match_creator_comma_order"] == 1 and ctr["miss_creator"] == 1
    from transform.emitters import emit_ddbedm_triples
    rdf = record["edm"]["RDF"]
    assert streams["ddbedm"] == emit_ddbedm_triples(rdf, streams["ddbedm"][0].split()[-2][1:-1])[0]


def test_34_13_agent_order_does_not_change_the_output() -> None:
    agents = [_agent(LOCAL, "Goethe, Johann Wolfgang von"), _agent(GOETHE, "Johann Wolfgang von Goethe")]
    one, _, _ = _run_label(_record({"contributor": {"$": "Goethe, Johann Wolfgang von"}}, agents=agents))
    two, _, _ = _run_label(_record({"contributor": {"$": "Goethe, Johann Wolfgang von"}}, agents=agents[::-1]))
    assert sorted(one["mocho"]) == sorted(two["mocho"])


def test_34_14_agent_with_two_labels_is_one_target_labelled_with_the_matching_one() -> None:
    record = _record({"creator": {"$": "Goethe, J. W.", "lang": "de"}},
                     agents=[_agent(GOETHE, "Johann Wolfgang von Goethe", "J. W. Goethe")])
    streams, _, _ = _run_label(record)
    labels = [l for l in _node_lines(streams["mocho"], DCT_C[1:-1]) if RDFS_LABEL in l]
    assert len(labels) == 1 and '"J. W. Goethe"@de' in labels[0]


def test_34_16_matched_contributor_in_a_lido_event_takes_the_role_property() -> None:
    record = _record({"contributor": {"$": "Goethe, Johann Wolfgang von"}, "hasMet": {"resource": EVENT}},
                     sector=2, mt="mt003", agents=[_agent(GOETHE, "Johann Wolfgang von Goethe")],
                     events=[_event(participants=(GOETHE,), lido="lido00228")])
    streams, _, _ = _run_label(record)
    assert _objects(streams["mocho"], RDAM_P30083) == [DCT_C]


def test_34_18_bare_prefix_left_by_b_matches_a_record_agent() -> None:
    record = _record({"creator": {"resource": BARE, "$": "Goethe, Johann Wolfgang von"}},
                     agents=[_agent(GOETHE, "Johann Wolfgang von Goethe")])
    streams, _, ctr = _run_label(record)
    assert _objects(streams["mocho"], DCT_CREATOR) == [DCT_C]
    assert ctr["match_creator_comma_order"] == 1


def test_34_19_empty_name_is_not_counted() -> None:
    _, _, ctr = _run_label(_record({"creator": {"$": "  "}}, agents=[_agent(GOETHE, "Goethe")]))
    assert sum(ctr.values()) == 0


def test_34_20_bracket_in_the_first_part_turns_under_value_nb() -> None:
    karl = [("http://d-nb.info/gnd/5", "x", [("Herzog Karl August", "")])]
    assert match_agent_label("Karl August (1758-1828), Herzog", karl)[::3] == ("match", "value_nb")


# ── Draft 34 amendment 1 `subject-only candidates` (gemea #37), spec 34-20261216 §D ──────────────────────────

WORK = "http://d-nb.info/gnd/4441165-0"          # a GND Work delivered as an Agent labelled with a person's name
WORK_HTTPS = "<https://d-nb.info/gnd/4441165-0>"
NEUMANN = "Neumann, Johann Georg"


def _subject_record(cho: dict[str, Any] | None = None, agents: list[Any] | None = None,
                    events: list[Any] | None = None, subject_key: str = "dcSubject", subject: str = WORK,
                    **kw: Any) -> dict[str, Any]:
    """MY4DAFKL shape: a name-only creator equal to the label of an Agent the record uses only as a subject."""
    body = {"creator": {"$": NEUMANN, "lang": "zxx"}, subject_key: [{"resource": subject}], **(cho or {})}
    return _record(body, agents=agents if agents is not None else [_agent(WORK, NEUMANN)], events=events, **kw)


NO_URIS: frozenset[str] = frozenset()   # an agent set without the test's targets: the narrow rule drops


def _pred(record: dict[str, Any], links: AgentLinks | None = None,
          uris: frozenset[str] | None = NO_URIS) -> tuple[Any, Any, Any]:
    mc, ht, at, cpa, lido = _fixture_configs()
    streams, werk, _, pred = transform_record(record, None, mc, ht, at, cpa, lido, agent_links=links,
                                              agent_uris=uris)
    return streams, werk, pred


def _run_sub(record: dict[str, Any], links: AgentLinks | None = None,
             uris: frozenset[str] | None = NO_URIS) -> tuple[Any, Any, Any]:
    streams, werk, pred = _pred(record, links, uris)
    return streams, werk, pred["agent_label"]


def _agent_nodes(lines: list[str], iri: str) -> list[str]:
    return [l for l in _node_lines(lines, iri) if RDF_TYPE in l and MOCHO_AGENT in l]


def test_34a_1_subject_only_agent_gives_no_iri_and_keeps_the_literal() -> None:
    streams, _, ctr = _run_sub(_subject_record())
    mocho = streams["mocho"]
    assert not _objects(mocho, DCT_CREATOR) and not _objects(mocho, HAS_CREATOR)
    assert [l.split(" ", 2)[2].rsplit(" ", 2)[0] for l in _cho_lines(mocho, DC_CREATOR)] == [f'"{NEUMANN}"@zxx']
    assert not _agent_nodes(mocho, WORK_HTTPS[1:-1])
    assert (ctr["subject_only_dropped"], ctr["subject_only_changed_creator"], ctr["miss_creator"]) == (1, 1, 1)


def test_34a_2_contributor_stays_a_literal_with_no_role_line() -> None:
    record = _record({"contributor": {"$": NEUMANN}, "dcSubject": {"resource": WORK}}, sector=2, mt="mt003",
                     agents=[_agent(WORK, NEUMANN)])
    streams, _, pred = _pred(record)
    mocho = streams["mocho"]
    assert _cho_lines(mocho, DC_CONTRIB) and not _objects(mocho, DCT_CONTRIB)
    assert not [l for l in mocho if WORK_HTTPS in l and "rdaregistry" in l]
    assert pred["agent_label"]["subject_only_changed_contributor"] == 1
    assert not any(v for k, v in pred["contributor_event"].items() if k.endswith("_matched"))


@pytest.mark.parametrize("extra", [
    {"contributor": {"resource": WORK, "$": "x"}},
    {"dcPublisher": {"resource": WORK, "$": "x"}},
])
def test_34a_3_and_4_a_subject_that_is_also_a_contributor_or_publisher_still_matches(extra: dict[str, Any]) -> None:
    streams, _, ctr = _run_sub(_subject_record(cho=extra))
    assert _objects(streams["mocho"], DCT_CREATOR) == [WORK_HTTPS]
    assert ctr["match_creator_exact"] == 1 and ctr["subject_only_dropped"] == 0
    assert ctr["subject_only_changed_creator"] == 0


def test_34a_5_a_subject_that_is_another_creator_matches_then_merges() -> None:
    record = _subject_record(cho={"creator": [{"$": NEUMANN}, {"resource": WORK, "$": "y"}]})
    streams, _, pred = _pred(record)
    assert _objects(streams["mocho"], DCT_CREATOR) == [WORK_HTTPS]
    assert len(_agent_nodes(streams["mocho"], WORK_HTTPS[1:-1])) == 1
    assert pred["agent_resolution"]["agent_resolved_duplicate"] == 1
    assert pred["agent_label"]["match_creator_exact"] == 1


@pytest.mark.parametrize("has_met", [True, False])
def test_34a_6_an_event_participant_is_a_candidate_with_or_without_has_met(has_met: bool) -> None:
    cho = {"hasMet": {"resource": EVENT}} if has_met else {}
    record = _subject_record(cho=cho, events=[_event(participants=(WORK,))])
    _, _, ctr = _run_sub(record)
    assert ctr["match_creator_exact"] == 1 and ctr["subject_only_dropped"] == 0


@pytest.mark.parametrize("subject_key", ["dcTermsSubject", "dcTermSubject"])
def test_34a_7_each_subject_key_drops(subject_key: str) -> None:
    _, _, ctr = _run_sub(_subject_record(subject_key=subject_key))
    assert ctr["subject_only_dropped"] == 1 and ctr["miss_creator"] == 1


ORG = "deutsche-digitale-bibliothek.de/organization/" + "C4" * 16


@pytest.mark.parametrize("subject, about", [
    ("https://d-nb.info/gnd/4441165-0", WORK),        # https subject, http Agent
    (WORK + "/", WORK),                               # trailing slash
])
def test_34a_8_target_key_forms_are_one_target(subject: str, about: str) -> None:
    _, _, ctr = _run_sub(_subject_record(subject=subject, agents=[_agent(about, NEUMANN)]))
    assert ctr["subject_only_dropped"] == 1 and ctr["miss_creator"] == 1


@pytest.mark.parametrize("subject, about", [
    (f"https://www.{ORG}", f"http://www.{ORG}"),      # DDB organisation, https vs http
    (f"http://www.{ORG}", f"https://www.{ORG}"),
])
def test_34a_8_subject_only_ddb_organisation_is_one_target_and_now_kept(subject: str, about: str) -> None:
    _, _, ctr = _run_sub(_subject_record(subject=subject, agents=[_agent(about, NEUMANN)]))
    assert ctr["subject_only_kept"] == 1 and ctr["subject_only_dropped"] == 0
    assert ctr["match_creator_exact"] == 1   # amendment 3: only check-digit GND IDs are dropped


def test_34a_9_a_subject_resource_with_two_iris_gives_two_subject_targets() -> None:
    other = "http://d-nb.info/gnd/4441160-1"
    record = _subject_record(subject=f"{other} {WORK}",
                             cho={"contributor": {"$": "Kirchner, Carl Christian"}},
                             agents=[_agent(WORK, NEUMANN), _agent(other, "Kirchner, Carl Christian")])
    _, _, ctr = _run_sub(record)
    assert ctr["subject_only_dropped"] == 2
    assert ctr["miss_creator"] == 1 and ctr["miss_contributor"] == 1


def test_34a_10_a_subject_only_twin_no_longer_ties() -> None:
    person = "http://d-nb.info/gnd/118735217"
    record = _subject_record(agents=[_agent(WORK, NEUMANN), _agent(person, NEUMANN)])
    streams, _, ctr = _run_sub(record)
    assert _objects(streams["mocho"], DCT_CREATOR) == ["<https://d-nb.info/gnd/118735217>"]
    assert ctr["match_creator_exact"] == 1 and ctr["tie_creator"] == 0
    assert ctr["subject_only_changed_creator"] == 1


def test_34a_11_two_subject_only_twins_give_a_miss_not_a_tie() -> None:
    other = "http://d-nb.info/gnd/4441160-1"
    record = _subject_record(subject=f"{WORK} {other}", agents=[_agent(WORK, NEUMANN), _agent(other, NEUMANN)])
    _, _, ctr = _run_sub(record)
    assert ctr["miss_creator"] == 1 and ctr["tie_creator"] == 0
    assert ctr["subject_only_dropped"] == 2 and ctr["subject_only_changed_creator"] == 1


def test_34a_12_a_subject_only_drop_reaches_the_link_table() -> None:
    links = AgentLinks(labels={NEUMANN: ("http://d-nb.info/gnd/118735217", "gnd_number")}, forms=LINKS.forms)
    streams, _, _ = _run_sub(_subject_record(), links)
    assert _objects(streams["mocho"], DCT_CREATOR) == ["<https://d-nb.info/gnd/118735217>"]


def test_34a_13_a_record_without_subjects_is_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    record = _record({"creator": {"$": NEUMANN}}, agents=[_agent(WORK, NEUMANN)])
    new, _, ctr = _run_sub(record)
    _without_amendment(monkeypatch)
    old, _, _ = _run_sub(record)
    assert new == old and ctr["match_creator_exact"] == 1
    assert ctr["subject_only_dropped"] == 0


def test_34a_14_werk_staging_keeps_the_literal_and_drops_the_subject_iri() -> None:
    record = _subject_record(cho={"creator": [{"$": NEUMANN, "lang": "zxx"},
                                              {"resource": "http://d-nb.info/gnd/119424304",
                                               "$": "Kirchner, Carl Christian"}]},
                             sector=2, mt="mt003", htype="htype_021")
    _, werk, _ = _run_sub(record)
    assert werk["creator_uris"] == ["https://d-nb.info/gnd/119424304"]
    assert werk["creator_literals"] == [NEUMANN]


def _without_amendment(monkeypatch: pytest.MonkeyPatch) -> None:
    """split_candidates as before amendment 1: every candidate kept."""
    from transform import agent_resolution
    original = agent_resolution.split_candidates

    def all_kept(cho: dict[str, Any], rdf: dict[str, Any],
                 uris: frozenset[str] | None) -> tuple[list[Any], list[Any], int]:
        kept, dropped, _ = original(cho, rdf, uris)
        return kept + dropped, [], 0

    monkeypatch.setattr(agent_resolution, "split_candidates", all_kept)


def test_34a_15_ddbedm_and_prov_identical_to_the_run_without_amendment(monkeypatch: pytest.MonkeyPatch) -> None:
    record = _subject_record()
    new, _, _ = _run_sub(record)
    _without_amendment(monkeypatch)
    old, _, _ = _run_sub(record)
    assert new["ddbedm"] == old["ddbedm"] and new["prov"] == old["prov"]
    assert new["mocho"] != old["mocho"]
    assert _objects(old["mocho"], DCT_CREATOR) == [WORK_HTTPS]   # the defect the amendment removes


def _agent_set(tmp_path: Path, *uris: str) -> Path:
    duckdb = pytest.importorskip("duckdb")
    path = tmp_path / "agent_labels.duckdb"
    con = duckdb.connect(str(path))
    con.execute("CREATE TABLE agent_labels (uri VARCHAR PRIMARY KEY, label VARCHAR)")
    for uri in uris:
        con.execute("INSERT INTO agent_labels VALUES (?, 'x')", [uri])
    con.close()
    return path


def test_34a_16_cli_writes_the_three_counters_into_the_stats(tmp_path: Path) -> None:
    jsonl = tmp_path / "in.jsonl"
    jsonl.write_text(json.dumps(_subject_record()) + "\n", encoding="utf-8")
    uris = _agent_set(tmp_path, "http://d-nb.info/gnd/1-2")
    run = subprocess.run([sys.executable, "-m", "transform", "--jsonl", str(jsonl), "--outdir",
                          str(tmp_path / "out"), "--stats", "full", "--agent-uris", str(uris)],
                         cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, check=False)
    assert run.returncode == 0, run.stderr
    stats = json.loads(next((tmp_path / "out").glob("*-stats.json")).read_text(encoding="utf-8"))
    label = stats["records"]["agent_label"]
    assert (label["subject_only_dropped"], label["subject_only_changed_creator"],
            label["subject_only_changed_contributor"]) == (1, 1, 0)
