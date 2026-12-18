"""Tests for draft 15 `agent roles` (gemea #19): bracket role parts of creator and contributor values.

Spec: sprint-01 draft 15, tests 1–26. Synthetic records shaped like the spec's examples
(Pisarek 2277HOLC, Wagner 22I5HALV, Maggiotto 2HJARMJW, Gebrüder Schumann 23L7O7, LRSQCW). Records of slot W and
RiC records are run through the emitters directly: no media-type row of the fixture config dispatches to them.
"""

from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_transform import _fixture_configs  # type: ignore[import-not-found]

from transform.agent_resolution import AgentLinks, attach_roles
from transform.agent_roles import (
    MAP_EXCLUDED_CARDS,
    RoleCtx,
    is_date_part,
    load_role_lookup,
    map_signal,
    parse_role_parts,
    role_preds,
)
from transform.constants import DEFAULT_ROLE_LOOKUP, MOCHO_AGENT, RDF_TYPE, RDFS_LABEL
from transform.emitters import emit_creator_triples
from transform.transform import transform_record

ROOT = Path(__file__).resolve().parents[3]
LOOKUP = load_role_lookup(DEFAULT_ROLE_LOOKUP)
M = "https://gemea.ise.fiz-karlsruhe.de/mocho/"
OBJ = "A" * 32
CHO = f"<{M}{OBJ}>"
GRAPH = "https://gemea.ise.fiz-karlsruhe.de/graph/mocho"
LIDO = "http://terminology.lido-schema.org/"
GND, GND_HTTPS = "http://d-nb.info/gnd/117113670", "https://d-nb.info/gnd/117113670"
GND2_HTTPS = "https://d-nb.info/gnd/118678809"
PART = "P" * 32
AGENT = [{"about": GND, "prefLabel": [{"$": "Agent"}]}]   # the record's edm:Agent: Track 2 dcterms:creator

MOCHO = "https://w3id.org/mocho#"
RDAM = "http://rdaregistry.info/Elements/m/object/"
RDAW = "http://rdaregistry.info/Elements/w/object/"
DCT_CREATOR = "http://purl.org/dc/terms/creator"
DCT_CONTRIB = "http://purl.org/dc/terms/contributor"
DC_CREATOR = "http://purl.org/dc/elements/1.1/creator"
DC_CONTRIB = "http://purl.org/dc/elements/1.1/contributor"
RICO_HAS_CREATOR = "https://www.ica.org/standards/RiC/ontology#hasCreator"
C10007 = "http://rdaregistry.info/Elements/c/C10007"      # rdac:C10007 "Manifestation"
C10001 = "http://rdaregistry.info/Elements/c/C10001"      # rdac:C10001 "Work"
RICO_RECORD = "https://www.ica.org/standards/RiC/ontology#Record"


# ── Helpers ──────────────────────────────────────────────────────────────────────────────────────────────

def _record(cho: dict, sector: int = 7, mt: str = "mt002", events: list | None = None,
            agents: list | None = None) -> dict:
    """sector 7 + mt002 → mocho:Manifestation (creator row dcterms:creator); 2 + mt003 → rdac:C10007."""
    rdf: dict = {"ProvidedCHO": {"about": f"http://www.deutsche-digitale-bibliothek.de/item/{OBJ}", **cho},
                 "Concept": [{"about": f"http://ddb.vocnet.org/medientyp/{mt}"},
                             {"about": f"http://ddb.vocnet.org/sparte/sparte00{sector}"}]}
    if events:
        rdf["Event"] = events
    if agents:
        rdf["Agent"] = agents
    return {"edm": {"RDF": rdf}}


def _with_event(cho: dict, about: str = "E" * 32) -> dict:
    return {**cho, "hasMet": {"resource": about}}


def _event(lido: str, *participants: str, about: str = "E" * 32) -> dict:
    return {"about": about, "hasType": {"resource": LIDO + lido},
            "P11_had_participant": [{"resource": p} for p in participants]}


def _run(record: dict, roles: dict | None = LOOKUP, links: AgentLinks | None = None) -> tuple[dict, dict]:
    mc, ht, at, cpa, lido = _fixture_configs()
    streams, _, _, pred = transform_record(record, None, mc, ht, at, cpa, lido, agent_links=links,
                                           role_lookup=roles)
    return streams, pred["agent_roles"]


def _emit_creator(values: list[dict], target_class: str, wemi: str, cho: dict | None = None) -> tuple[list, RoleCtx]:
    """emit_creator_triples on values with their roles attached, for a record of class target_class."""
    vals = [dict(v) for v in values]
    attach_roles(vals, cho or {}, {}, LOOKUP)
    ctx = RoleCtx(wemi, "s", target_class)
    lines = emit_creator_triples(CHO, vals, {}, target_class, _fixture_configs()[3], GRAPH, roles=ctx)
    return lines, ctx


def _links(lines: list[str], iri: str = GND_HTTPS) -> list[str]:
    """Predicates of the CHO lines that point to iri, sorted."""
    return sorted(line.split()[1][1:-1] for line in lines if line.startswith(CHO + " ") and f" <{iri}> " in line)


def _literals(lines: list[str], pred: str) -> list[str]:
    return [line.split(" ", 2)[2].rsplit(" <", 1)[0] for line in lines if line.startswith(f"{CHO} <{pred}> \"")]


def _labels(lines: list[str], iri: str = GND_HTTPS) -> list[str]:
    return [line for line in lines if line.startswith(f"<{iri}> <{RDFS_LABEL}> ")]


def _parts(name: str, signal: bool = False, stifter: int | None = None) -> list[str]:
    """role_string of each role row parse_role_parts picks for name."""
    return [row.role_string for row, _ in parse_role_parts(name, LOOKUP, signal, stifter)["rows"]]


def _preds(name: str, wemi: str) -> list[str]:
    role = parse_role_parts(name, LOOKUP, False, None)
    role["merged"] = []
    return sorted(p for p, _ in role_preds(role, wemi))


# ── 1–4: reading the role ────────────────────────────────────────────────────────────────────────────────

def test_1_date_parts_are_skipped_wherever_they_stand() -> None:
    assert _parts("Victor Angerer (Fotograf) (1839-1894)") == ["Fotograf"]
    assert _parts("Victor Angerer (1839-1894) (Fotograf)") == ["Fotograf"]
    assert is_date_part("Ca. 1800") and is_date_part("1799")
    assert not is_date_part("-1865") and not is_date_part("Fotograf")


def test_2_activity_without_member_gives_no_role_and_no_literal() -> None:
    result = parse_role_parts("Fellner, Ferdinand (1799) (Herstellung), 1799-1859 (Maler)", LOOKUP, False, None)
    assert [row.role_string for row, _ in result["rows"]] == ["Maler"]
    assert not result["keep_literal"] and not result["unmatched"]


def test_3_several_role_parts_give_each_distinct_predicate_once() -> None:
    assert _preds("Pisarek, Abraham (Fotografische Aufnahme) (Fotograf)", "M") == [MOCHO + "hasPhotographer"]
    assert _preds("Stoedtner, Franz (Lichtbildverlag) (Fotografische Aufnahme) (Fotograf)", "M") == sorted(
        [RDAM + "P30083", MOCHO + "hasPhotographer"])


def test_4_match_is_exact_and_whole_part() -> None:
    assert _parts("X (fotograf)") == [] and _parts("X (Fotografen)") == []
    assert _parts("X (Verlag, Herausgeber)") == ["Verlag, Herausgeber"]
    assert parse_role_parts("X (fotograf)", LOOKUP, False, None)["keep_literal"]


# ── 5–13: which property, P0 replacement, literals ───────────────────────────────────────────────────────

def test_5_library_record_engraver_replaces_has_creator_and_flags_the_conflict() -> None:
    streams, stats = _run(_record({"creator": [{"resource": GND, "$": "Pedro, Francesco del (Stecher)"}]},
                                  sector=2, mt="mt003", agents=AGENT))
    assert _links(streams["mocho"]) == sorted([DCT_CREATOR, RDAM + "P30070"])
    assert stats["dispatch"] == Counter({("http://ddb.vocnet.org/sparte/sparte002", C10007, "role_string",
                                          RDAM + "P30070", True): 1})


def test_6_library_record_artist_hub_replaces_has_creator() -> None:
    streams, _ = _run(_record({"creator": [{"resource": GND, "$": "Maggiotto, Francesco (Maler)"}]},
                              sector=2, mt="mt003", agents=AGENT))
    assert _links(streams["mocho"]) == sorted([DCT_CREATOR, MOCHO + "hasArtist"])


def test_7_and_8_work_role_on_m_record_takes_the_hub_and_question_mark_keeps_the_literal() -> None:
    name = "Theodor Wagner (Bildhauer) (1800-1880) (?)"
    streams, stats = _run(_record({"contributor": [{"resource": GND, "$": name}]}))
    lines = streams["mocho"]
    assert _links(lines) == sorted([DCT_CONTRIB, MOCHO + "hasSculptor"])
    assert not any("/Elements/w/" in line for line in lines)
    assert _literals(lines, DC_CONTRIB) == [f'"{name}"']
    assert stats["values"][("http://ddb.vocnet.org/sparte/sparte007", "literal_kept")] == 1


def test_9_unmatched_role_keeps_class_property_and_literal_without_role_line() -> None:
    streams, stats = _run(_record({"creator": [{"resource": GND, "$": "X (Druckerei)"}]}, sector=2, mt="mt003",
                                          agents=AGENT))
    lines = streams["mocho"]
    assert _links(lines) == sorted([DCT_CREATOR, MOCHO + "hasCreator"])
    assert _literals(lines, DC_CREATOR) == ['"X (Druckerei)"']
    assert not stats["dispatch"]
    assert stats["values"][("http://ddb.vocnet.org/sparte/sparte002", "role_part_unmatched")] == 1


def test_10_all_parts_role_parts_keep_no_literal() -> None:
    streams, _ = _run(_record({"contributor": [{"resource": GND,
                                                "$": "Pisarek, Abraham (Fotografische Aufnahme) (Fotograf)"}]}))
    assert _literals(streams["mocho"], DC_CONTRIB) == []
    assert MOCHO + "hasPhotographer" in _links(streams["mocho"])


def test_11_work_record_artist_object_variant_replaces_the_work_creator_property() -> None:
    lines, _ = _emit_creator([{"resource": GND, "$": "Maggiotto, Francesco (Maler)"}], C10001, "W")
    links = _links(lines, GND)
    assert links == [RDAW + "P10058"]
    assert "http://rdaregistry.info/Elements/w/P10065" not in links


def test_12_work_record_manifestation_role_takes_the_hub() -> None:
    lines, _ = _emit_creator([{"resource": GND, "$": "Cavalli, Nicolò (Verlag)"}], C10001, "W")
    links = _links(lines, GND)
    assert MOCHO + "hasPublisher" in links
    assert not any(p.startswith("http://rdaregistry.info/Elements/m/") for p in links)


def test_13_rico_record_takes_hubs_and_keeps_rico_has_creator() -> None:
    lines, _ = _emit_creator([{"resource": GND, "$": "A (Maler)"}], RICO_RECORD, "")
    assert _links(lines, GND) == sorted([MOCHO + "hasArtist", RICO_HAS_CREATOR])
    lines, _ = _emit_creator([{"resource": GND, "$": "A (Verlag)"}], RICO_RECORD, "")
    assert _links(lines, GND) == sorted([MOCHO + "hasPublisher", RICO_HAS_CREATOR])


# ── 14–19: contributors, unlinked values, resolution, merges ─────────────────────────────────────────────

def test_14_contributor_role_replaces_the_event_property_and_flags_the_conflict() -> None:
    record = _record(_with_event({"contributor": [{"resource": GND, "$": "Pisarek, Abraham (Fotograf)"}]}),
                     events=[_event("lido00228", GND)])
    streams, stats = _run(record)
    links = _links(streams["mocho"])
    assert MOCHO + "hasPhotographer" in links
    assert "http://rdaregistry.info/Elements/m/P30083" not in links
    assert list(stats["dispatch"]) == [("http://ddb.vocnet.org/sparte/sparte007", MOCHO + "Manifestation",
                                        "hub_fallback", MOCHO + "hasPhotographer", True)]


def test_15_value_without_iri_stays_the_delivered_literal() -> None:
    name = "Gebrüder Schumann (Production) (Verlag)"
    streams, stats = _run(_record({"creator": [{"$": name}]}))
    lines = streams["mocho"]
    assert _literals(lines, DC_CREATOR) == [f'"{name}"']
    assert not stats["dispatch"]
    assert stats["values"][("http://ddb.vocnet.org/sparte/sparte007", "role_unlinked")] == 1


def test_16_link_table_value_gets_role_and_bare_label() -> None:
    links = AgentLinks(labels={"Pisarek, Abraham": ("http://d-nb.info/gnd/11250776X", "gnd_number")},
                       t4=set(), forms=frozenset({"gnd_number"}), build_info={})
    streams, _ = _run(_record({"contributor": [{"$": "Pisarek, Abraham (Fotografische Aufnahme) (Fotograf)"}]},
                              sector=5), links=links)
    lines = streams["mocho"]
    iri = "https://d-nb.info/gnd/11250776X"
    assert _links(lines, iri) == sorted([DCT_CONTRIB, MOCHO + "hasPhotographer"])
    assert [line.split(" ", 2)[2].rsplit(" <", 1)[0] for line in _labels(lines, iri)] == ['"Pisarek, Abraham"']


def test_17_bare_prefix_with_participant_gets_the_role_on_the_agent_iri() -> None:
    name = "Ranft-Schinke, Dagmar (Herstellung) (Künstler/in)"
    record = _record(_with_event({"creator": [{"resource": "http://d-nb.info/gnd/", "$": name}]}),
                     events=[_event("lido00007", PART)],
                     agents=[{"about": PART, "prefLabel": [{"$": "Ranft-Schinke, Dagmar"}]}])
    streams, _ = _run(record)
    iri = f"{M}agent/{PART}"
    assert MOCHO + "hasArtist" in _links(streams["mocho"], iri)
    assert any('"Ranft-Schinke, Dagmar"' in line for line in _labels(streams["mocho"], iri))


def test_18_two_values_one_iri_two_roles_give_one_line_each_and_one_node() -> None:
    values = [{"resource": GND, "$": "Maggiotto, Francesco (Herstellung) (Inventor)"},
              {"resource": GND, "$": "Maggiotto, Francesco (Herstellung) (Maler)"}]
    streams, _ = _run(_record({"creator": values}))
    lines = streams["mocho"]
    assert _links(lines) == sorted([DCT_CREATOR, MOCHO + "hasArtist", MOCHO + "hasDesigner"])
    assert sum(1 for line in lines if line.startswith(f"<{GND_HTTPS}> <{RDF_TYPE}> <{MOCHO_AGENT}>")) == 1
    assert _literals(lines, DC_CREATOR) == []


def test_19_http_and_https_give_one_role_line_and_a_two_iri_resource_gets_both() -> None:
    values = [{"resource": GND, "$": "A (Maler)"}, {"resource": GND_HTTPS, "$": "A (Maler)"}]
    streams, _ = _run(_record({"creator": values}))
    roles = [line for line in streams["mocho"] if f"<{MOCHO}hasArtist>" in line]
    assert len(roles) == 1
    streams, _ = _run(_record({"creator": [{"resource": f"{GND} {GND2_HTTPS}", "$": "A (Maler)"}]}))
    assert MOCHO + "hasArtist" in _links(streams["mocho"])
    assert MOCHO + "hasArtist" in _links(streams["mocho"], GND2_HTTPS)


# ── 20–22: conditions and status ─────────────────────────────────────────────────────────────────────────

def test_20_zeichner_takes_the_cartographer_variant_only_with_a_map_signal_on_w() -> None:
    value = [{"resource": GND, "$": "A (Zeichner)"}]
    lines, _ = _emit_creator(value, C10007, "M", {"dcType": [{"$": "Landkarte"}]})
    assert _links(lines, GND) == [MOCHO + "hasCreator"]
    lines, _ = _emit_creator(value, C10001, "W", {"dcType": [{"$": "Landkarte"}]})
    assert _links(lines, GND) == [RDAW + "P10052"]
    for dc_type in ("Plan", "Postkarte"):
        lines, _ = _emit_creator(value, C10001, "W", {"dcType": [{"$": dc_type}]})
        assert _links(lines, GND) == [MOCHO + "hasCreator"]
    assert map_signal("htype_019", []) and not map_signal("htype_021", ["Ansichtskarte"])


def test_20_map_word_pattern_is_the_sql_pattern_verbatim() -> None:
    sql = (ROOT / "queries/sql/analysis/agent_role_zeichner_map_signal.sql").read_text(encoding="utf-8")
    ported = re.search(r"NOT regexp_matches\(x, '([^']*)'\)", sql)
    assert ported is not None and ported.group(1) == MAP_EXCLUDED_CARDS


def test_21_stifter_option_follows_the_same_agent_event_type() -> None:
    name = "Müller, Hans (Stifter)"
    agents = [{"about": PART, "prefLabel": [{"$": "Müller, Hans"}]}]
    streams, stats = _run(_record(_with_event({"creator": [{"resource": GND, "$": name}]}),
                                  events=[_event("lido00001", PART)], agents=agents))
    assert MOCHO + "hasFormerOwner" in _links(streams["mocho"])
    assert {key[2] for key in stats["dispatch"]} == {"event_type_tiebreak"}
    streams, _ = _run(_record({"creator": [{"resource": GND, "$": name}]}))
    assert MOCHO + "hasCommissioner" in _links(streams["mocho"])


def test_22_hold_and_deferred_keep_today_with_the_literal() -> None:
    for name, outcome in (("A (Widmungsempfänger)", "role_on_hold"), ("A (Digitalisierung)", "role_deferred")):
        streams, stats = _run(_record({"creator": [{"resource": GND, "$": name}]}, sector=2, mt="mt003",
                                      agents=AGENT))
        lines = streams["mocho"]
        assert _links(lines) == sorted([DCT_CREATOR, MOCHO + "hasCreator"])
        assert _literals(lines, DC_CREATOR) == [f'"{name}"']
        assert stats["values"][("http://ddb.vocnet.org/sparte/sparte002", outcome)] == 1
    assert _parts("A (Aufnahme) (Digitalisierung)") == []


# ── 23–26: labels, switch-off, loader, ddbedm ────────────────────────────────────────────────────────────

def test_23_and_24_label_is_the_bare_name_and_role_lookup_none_writes_today() -> None:
    value = {"contributor": [{"resource": GND, "$": "Pisarek, Abraham (Fotografische Aufnahme) (Fotograf)"}]}
    for roles in (LOOKUP, None):
        streams, stats = _run(_record(value), roles=roles)
        lines = streams["mocho"]
        assert [line.split(" ", 2)[2].rsplit(" <", 1)[0] for line in _labels(lines)] == ['"Pisarek, Abraham"']
    assert _links(lines) == [DCT_CONTRIB]
    assert not stats["dispatch"] and not stats["values"]
    assert _literals(lines, DC_CONTRIB) == []


def _write_lookup(tmp_path: Path, edit) -> Path:
    with open(DEFAULT_ROLE_LOOKUP, encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    rows = edit(rows)
    path = tmp_path / "lookup.csv"
    with open(path, "w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows(rows)
    return path


def test_25_loader_rejects_bad_tables_naming_the_row(tmp_path: Path) -> None:
    no_level = _write_lookup(tmp_path, lambda rows: [[c for i, c in enumerate(r) if i != rows[0].index("level")]
                                                     for r in rows])
    with pytest.raises(ValueError, match="level"):
        load_role_lookup(no_level)

    def bad_level(rows):
        rows[1][rows[0].index("level")] = "Werk"
        return rows
    with pytest.raises(ValueError, match="Werk"):
        load_role_lookup(_write_lookup(tmp_path, bad_level))

    def bad_member(rows):
        rows[1][rows[0].index("rda_member")] = "rdam:P99999"
        return rows
    with pytest.raises(ValueError, match="P99999"):
        load_role_lookup(_write_lookup(tmp_path, bad_member))


def test_25_cli_bad_lookup_exits_1_and_writes_the_two_stats_files(tmp_path: Path) -> None:
    jsonl = tmp_path / "in.jsonl"
    jsonl.write_text(json.dumps(_record({"creator": [{"resource": GND, "$": "A (Maler)"}]})) + "\n",
                     encoding="utf-8")

    def cli(*extra: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-m", "transform", "--jsonl", str(jsonl), "--outdir",
                               str(tmp_path / "out"), "--stats", "full", *extra],
                              cwd=ROOT / "scripts", capture_output=True, text=True, check=False)
    missing = tmp_path / "nope.csv"
    run = cli("--role-lookup", str(missing))
    assert run.returncode == 1 and str(missing) in run.stderr
    run = cli()
    assert run.returncode == 0, run.stderr
    with open(tmp_path / "out" / "in-agent-role-dispatch.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert [(r["predicate"], r["n_pairs"], r["n_records"]) for r in rows] == [(MOCHO + "hasArtist", "1", "1")]
    stats = json.loads((tmp_path / "out" / "in-stats.json").read_text(encoding="utf-8"))
    assert stats["records"]["agent_roles"]["values"]["role_linked"] == 1


def test_26_ddbedm_and_prov_unchanged_by_the_role_step() -> None:
    record = _record({"creator": [{"resource": GND, "$": "Maggiotto, Francesco (Maler) (?)"}],
                      "contributor": [{"$": "Pisarek, Abraham (Fotograf)"}]}, sector=2, mt="mt003")
    with_roles, _ = _run(record)
    without, _ = _run(record, roles=None)
    assert with_roles["ddbedm"] == without["ddbedm"]
    assert with_roles["prov"] == without["prov"]
    assert with_roles["mocho"] != without["mocho"]
