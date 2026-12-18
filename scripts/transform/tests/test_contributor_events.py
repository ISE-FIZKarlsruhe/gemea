"""Tests for draft 35 `contributor event roles` (gemea #38): contributors in events of several LIDO types.

Spec: sprint-01 draft 35, tests 1–13 (test 14 is draft 15's). Synthetic records shaped like
the spec's examples (TNX6, IGZ6, JU3R2, Pindarus).
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_transform import _fixture_configs  # type: ignore[import-not-found]

from transform.agent_resolution import CONTRIBUTOR_EVENT_KEYS
from transform.constants import MOCHO_AGENT, RDF_TYPE
from transform.emitters import emit_contributor_triples, rda_object_variant
from transform.transform import transform_record

OBJ = "A" * 32
CHO = f"<https://gemea.ise.fiz-karlsruhe.de/mocho/{OBJ}>"
LIDO = "http://terminology.lido-schema.org/"
GND = "http://d-nb.info/gnd/116584149"
GND_HTTPS = "https://d-nb.info/gnd/116584149"
ORG = "http://www.deutsche-digitale-bibliothek.de/organization/" + "O" * 32
HAS_CREATOR = "https://w3id.org/mocho#hasCreator"
DCT_CONTRIB = "http://purl.org/dc/terms/contributor"
DC_CONTRIB = "http://purl.org/dc/elements/1.1/contributor"
# object variants, as written for IRI objects (draft 28)
RDAM_P30081 = rda_object_variant("http://rdaregistry.info/Elements/m/P30081")   # rdam:P30081 "has producer agent of unpublished manifestation"
RDAW_P10051 = rda_object_variant("http://rdaregistry.info/Elements/w/P10051")   # rdaw:P10051 "has designer agent"
RDAW_P10056 = rda_object_variant("http://rdaregistry.info/Elements/w/P10056")   # rdaw:P10056 "has photographer agent of work"
RICO = "https://www.ica.org/standards/RiC/ontology#"


def _event(about: str, lido: str | None, *participants: str) -> dict:
    event: dict = {"about": about, "P11_had_participant": [{"resource": p} for p in participants]}
    if lido:
        event["hasType"] = {"resource": LIDO + lido}
    return event


def _record(contributors: list[dict], events: list[dict], sector: int = 7, mt: str = "mt002",
            htype: str | None = None, agents: list[dict] | None = None) -> dict:
    """sector 7 + mt002 → mocho:Manifestation; 2 + mt003 → rdac:C10007; 2 + mt001 → aco:AudioManifestation."""
    cho: dict = {"about": f"http://www.deutsche-digitale-bibliothek.de/item/{OBJ}", "contributor": contributors}
    if htype:
        cho["hierarchyType"] = htype
    rdf: dict = {"ProvidedCHO": cho, "Event": events,
                 "Concept": [{"about": f"http://ddb.vocnet.org/medientyp/{mt}"},
                             {"about": f"http://ddb.vocnet.org/sparte/sparte00{sector}"}]}
    if agents:
        rdf["Agent"] = agents
    return {"edm": {"RDF": rdf}}


def _run(record: dict) -> tuple[list[str], dict]:
    mc, ht, at, cpa, lido = _fixture_configs()
    streams, _, _, pred = transform_record(record, None, mc, ht, at, cpa, lido)
    return streams["mocho"], pred["contributor_event"]


def _links(lines: list[str], iri: str = GND_HTTPS) -> list[str]:
    """Predicates of the CHO lines that point to iri, sorted."""
    return sorted(line.split()[1][1:-1] for line in lines if line.startswith(CHO + " ") and f" <{iri}> " in line)


def _types(lines: list[str], iri: str = GND_HTTPS) -> int:
    return sum(1 for line in lines if line.startswith(f"<{iri}> <{RDF_TYPE}> <{MOCHO_AGENT}>"))


def test_1_specific_type_wins_over_fallback_in_any_order() -> None:
    events = [_event("E" * 32, "lido00012", GND), _event("F" * 32, "lido00030", GND)]
    value = [{"resource": GND, "$": "Schauspieler*in: Peter Esser (Orest)"}]
    lines, ctr = _run(_record(value, events))
    assert _links(lines) == [HAS_CREATOR]
    reverse, _ = _run(_record(value, list(reversed(events))))
    assert sorted(reverse) == sorted(lines)
    assert ctr["contributor_event_types_2plus_delivered"] == 1 and ctr["contributor_event_props_2plus_delivered"] == 0


def test_2_two_specific_types_on_a_work_give_both_properties_and_one_node() -> None:
    _, _, _, _, lido = _fixture_configs()
    ctr: Counter[str] = Counter()
    lines = emit_contributor_triples(
        CHO, [{"resource": GND, "$": "X"}], {GND: {LIDO + "lido00224", LIDO + "lido01127"}}, lido,
        "http://rdaregistry.info/Elements/c/C10001", "W", "g", event_ctr=ctr,
    )
    assert sorted(line.split()[1][1:-1] for line in lines if line.startswith(CHO)) == [RDAW_P10051, RDAW_P10056]
    assert sum(1 for line in lines if f" <{RDF_TYPE}> " in line) == 1
    assert ctr["contributor_event_props_2plus_delivered"] == 1


def test_3_both_types_fallback_give_one_dcterms_contributor() -> None:
    events = [_event("E" * 32, "lido00003", GND), _event("F" * 32, "lido00227", GND)]
    values = [{"resource": GND, "$": "Fries (Auftrag)"}, {"resource": GND, "$": "Fries (Provenienz)"}]
    lines, _ = _run(_record(values, events, sector=6))
    assert _links(lines) == [DCT_CONTRIB]


def test_4_production_and_commissioning_give_the_producer_property_once() -> None:
    events = [_event("E" * 32, "lido00007", GND), _event("F" * 32, "lido00226", GND)]
    values = [{"resource": GND, "$": "Karl August"}, {"resource": GND, "$": "Anna Amalia"}]
    lines, _ = _run(_record(values, events, sector=2, mt="mt003"))
    assert _links(lines) == [RDAM_P30081]
    assert not any(f" <{DC_CONTRIB}> " in line for line in lines)
    assert _types(lines) == 1


def test_5_audio_manifestation_has_no_event_column() -> None:
    events = [_event("E" * 32, "lido00003", GND), _event("F" * 32, "lido00030", GND)]
    values = [{"resource": GND, "$": "Arrigo Boito (Komposition)"}, {"resource": GND, "$": "Arrigo Boito (Performance)"}]
    lines, _ = _run(_record(values, events, sector=2, mt="mt001"))
    assert _links(lines) == [DCT_CONTRIB]


def test_6_matched_name_takes_the_event_role_or_dcterms_contributor() -> None:
    pindarus = "http://d-nb.info/gnd/118594427"
    agents = [{"about": pindarus, "prefLabel": {"$": "Pindarus"}}]
    value = [{"$": "Pindarus"}]
    lines, ctr = _run(_record(value, [_event("E" * 32, "lido00012", pindarus)], 2, "mt003", agents=agents))
    assert _links(lines, "https://d-nb.info/gnd/118594427") == [HAS_CREATOR]
    assert ctr["contributor_event_types_1_matched"] == 1
    lines, ctr = _run(_record(value, [], 2, "mt003", agents=agents))
    assert _links(lines, "https://d-nb.info/gnd/118594427") == [DCT_CONTRIB]
    assert ctr["contributor_event_none_matched"] == 1


def test_7_event_without_type_adds_nothing() -> None:
    lines, ctr = _run(_record([{"resource": GND, "$": "X"}], [_event("E" * 32, None, GND)]))
    assert _links(lines) == [DCT_CONTRIB]
    assert ctr["contributor_event_none_delivered"] == 1


def test_8_two_events_of_one_type_give_one_property() -> None:
    events = [_event("E" * 32, "lido00012", GND), _event("F" * 32, "lido00012", GND)]
    lines, ctr = _run(_record([{"resource": GND, "$": "X"}], events))
    assert _links(lines) == [HAS_CREATOR]
    assert ctr["contributor_event_types_1_delivered"] == 1


def test_9_counter_keys_are_complete_and_split_by_source() -> None:
    _, ctr = _run(_record([{"resource": GND, "$": "X"}, {"$": "no IRI"}], [_event("E" * 32, "lido00012", GND)]))
    assert set(ctr) == set(CONTRIBUTOR_EVENT_KEYS)
    assert sum(ctr.values()) == 1   # the literal without an IRI is not counted


def test_10_type_missing_from_the_table_is_fallback() -> None:
    events = [_event("E" * 32, "lido00012", GND), _event("F" * 32, "lido01145", GND)]
    lines, _ = _run(_record([{"resource": GND, "$": "X"}], events))
    assert _links(lines) == [HAS_CREATOR]
    lines, _ = _run(_record([{"resource": GND, "$": "X"}], [_event("F" * 32, "lido01145", GND)]))
    assert _links(lines) == [DCT_CONTRIB]


def test_11_rico_record_gets_creator_and_publisher() -> None:
    events = [_event("E" * 32, "lido00012", GND), _event("F" * 32, "lido00228", GND)]
    lines, _ = _run(_record([{"resource": GND, "$": "X"}], events, sector=1, mt="mt003", htype="htype_034"))
    assert _links(lines) == [RICO + "hasCreator", RICO + "hasPublisher"]


def test_12_two_values_on_one_https_gnd_and_one_ddb_org_give_one_line_and_node_each() -> None:
    for iri in (GND_HTTPS, ORG):
        values = [{"resource": iri, "$": "first"}, {"resource": iri, "$": "second"}]
        lines, _ = _run(_record(values, [_event("E" * 32, "lido00012", iri)]))
        assert _links(lines, iri) == [HAS_CREATOR]
        assert _types(lines, iri) == 1


def test_13_two_uris_in_one_resource_each_get_every_property() -> None:
    other = "http://d-nb.info/gnd/118540238"
    events = [_event("E" * 32, "lido00007", GND), _event("F" * 32, "lido00012", GND)]
    lines, _ = _run(_record([{"resource": f"{GND} {other}", "$": "X"}], events, sector=2, mt="mt003"))
    assert _links(lines) == sorted([RDAM_P30081, HAS_CREATOR])
    assert _links(lines, "https://d-nb.info/gnd/118540238") == sorted([RDAM_P30081, HAS_CREATOR])
