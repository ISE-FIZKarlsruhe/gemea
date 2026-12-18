"""Tests for event types from the portal view field "Ereignis" in graph/mocho (sprint-01 draft 45, gemea #54).

tgdk-D24 option A and its amendment (R1 edge whitespace, R2 indexing concepts only), under tgdk-D23.
Spec: sprint-01 draft 45 (test numbers below follow it).
"""

from __future__ import annotations

import copy
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from transform import make_ereignis_lookup
from transform.agent_roles import load_role_lookup
from transform.constants import (
    CONFIG_DIR,
    DEFAULT_EREIGNIS,
    DEFAULT_ROLE_LOOKUP,
    EVENT_TYPE_VIEW_KEYS,
    LIDO_UNKNOWN_EVENT_TYPES,
    MOCHO_NS,
    VIEW_FIELD_EREIGNIS,
)
from transform.emitters import (
    rda_object_variant,
    rdf_with_view_event_types,
    view_field_values,
)
from transform.loaders import (
    load_audio_type2class,
    load_class_prop_alignment,
    load_ereignis_event_types,
    load_htype_map,
    load_lido_event_types,
    load_mediatype_class,
)
from transform.merge import _merge_stats
from transform.transform import transform_record
from transform.utils import canonical_gnd, nest_event_type_view_counts

_FIXTURES = Path(__file__).parent / "fixtures"
_REFERENCE = make_ereignis_lookup.DEFAULT_REFERENCE
_ASVJ = "ASVJMB4F343CRM2O4JSZU3LQZUQLCIFM"
_23XJ = "23XJVF3IOKJAR2Y2ALXLDSWAIB2CZHRA"
_OBJ = "B" * 32
_LIDO = "http://terminology.lido-schema.org/"
_UNKNOWN = _LIDO + "lido00003"
# object variants, as written for IRI objects (draft 28)
_P30081 = rda_object_variant("http://rdaregistry.info/Elements/m/P30081")   # rdam:P30081 "has producer agent of unpublished manifestation"
_P10218 = rda_object_variant("http://rdaregistry.info/Elements/w/P10218")   # rdaw:P10218 "has place of origin of work"
_DCT_CONTRIB = "http://purl.org/dc/terms/contributor"
_DCT_SPATIAL = "http://purl.org/dc/terms/spatial"
_HAS_TIMESPAN = MOCHO_NS + "hasTimeSpan"
_HAS_CREATOR = MOCHO_NS + "hasCreator"
_RDAC_WORK = "http://rdaregistry.info/Elements/c/C10001"   # rdac:C10001 "Work"
_SECTOR7 = "http://ddb.vocnet.org/sparte/sparte007"
_MT002 = "http://ddb.vocnet.org/medientyp/mt002"
_P1, _P2 = "http://d-nb.info/gnd/118540238", "http://d-nb.info/gnd/118678809"
_PLACE = "http://d-nb.info/gnd/4066009-6"


@pytest.fixture(scope="module")
def configs() -> tuple[Any, ...]:
    return (
        load_mediatype_class(CONFIG_DIR / "lookup_mediatype_class.csv"),
        load_htype_map(CONFIG_DIR / "lookup_htype_doco_rico.csv"),
        load_audio_type2class(CONFIG_DIR / "audio_type2class.json"),
        load_class_prop_alignment(CONFIG_DIR / "lookup_class_prop_alignment.csv"),
        load_lido_event_types(CONFIG_DIR / "lido_event_types.csv"),
    )


@pytest.fixture(scope="module")
def lookup() -> dict[str, str]:
    return load_ereignis_event_types(DEFAULT_EREIGNIS)


@pytest.fixture(scope="module")
def roles() -> Any:
    return load_role_lookup(DEFAULT_ROLE_LOOKUP)


# ── helpers ───────────────────────────────────────────────────────────────────────────────────────────

def _fixture(obj_id: str) -> dict[str, Any]:
    with open(_FIXTURES / f"event_type_view_{obj_id}.json", encoding="utf-8") as f:
        record: dict[str, Any] = json.load(f)
    return record


def _run(record: dict[str, Any], configs: tuple[Any, ...], lookup: dict[str, str] | None,
         role_lookup: Any = None) -> tuple[dict[str, list[str]], dict[str, Any], dict[str, Any]]:
    mc, ht, at, cpa, lido = configs
    streams, _werk, dispatch, pred_info = transform_record(copy.deepcopy(record), None, mc, ht, at, cpa, lido,
                                                           role_lookup=role_lookup, ereignis_lookup=lookup)
    return streams, dispatch, pred_info


def _view(*values: Any, usage: str = "display") -> dict[str, Any]:
    field = {"id": VIEW_FIELD_EREIGNIS, "name": "Ereignis", "value": [{"content": v, "resource": None} for v in values]}
    return {"item": {"fields": [{"usage": usage, "field": [field]}]}}


def _event(about: str, *types: Any, participants: tuple[str, ...] = (), **extra: Any) -> dict[str, Any]:
    event: dict[str, Any] = {"about": about, **extra}
    if types:
        event["hasType"] = [t if not isinstance(t, str) or not t.startswith("http") else {"resource": t}
                            for t in types]
    if participants:
        event["P11_had_participant"] = [{"resource": p} for p in participants]
    return event


def _record(events: list[Any] | None, view: dict[str, Any] | None, cho: dict[str, Any] | None = None,
            **rdf_extra: Any) -> dict[str, Any]:
    """Sector 7 + mt002 → mocho:Manifestation."""
    rdf: dict[str, Any] = {
        "ProvidedCHO": {"about": f"http://www.deutsche-digitale-bibliothek.de/item/{_OBJ}", **(cho or {})},
        "Concept": [{"about": _MT002}, {"about": _SECTOR7}],
        **rdf_extra,
    }
    if events is not None:
        rdf["Event"] = events
    record: dict[str, Any] = {"edm": {"RDF": rdf}}
    if view is not None:
        record["view"] = view
    return record


def _objects(lines: list[str], pred: str) -> list[str]:
    return sorted(line.split(" ", 2)[2].rsplit(" <", 1)[0]
                  for line in lines if line.split(" ", 2)[1] == f"<{pred}>")


def _gnd(uri: str) -> str:
    return f"<{canonical_gnd(uri)}>"


def _ev(pred_info: dict[str, Any]) -> dict[str, int]:
    return {k: v for k, v in pred_info["event_type_view"].items() if v}


def _derive(record: dict[str, Any], lookup: dict[str, str]) -> tuple[dict[str, Any], Counter[str]]:
    ctr: Counter[str] = Counter()
    return rdf_with_view_event_types(record["edm"]["RDF"], record.get("view"), lookup, ctr), ctr


# ── 1–3: the saved examples ───────────────────────────────────────────────────────────────────────────

def test_01_asvjmb4f_production_from_view(configs: tuple[Any, ...], lookup: dict[str, str]) -> None:
    record = _fixture(_ASVJ)
    base, _, _ = _run(record, configs, None)
    new, dispatch, info = _run(record, configs, lookup)
    assert dispatch["target_class"] == MOCHO_NS + "Manifestation" and dispatch["wemi"] == "M"
    cho = f"<https://gemea.ise.fiz-karlsruhe.de/mocho/{_ASVJ}>"
    ts = f"_:ts_{_ASVJ}_0"
    graph = "<https://gemea.ise.fiz-karlsruhe.de/graph/mocho>"
    removed = sorted(set(base["mocho"]) - set(new["mocho"]))
    added = sorted(set(new["mocho"]) - set(base["mocho"]))
    assert removed == [f"{cho} <{_DCT_CONTRIB}> <https://d-nb.info/gnd/1153559412> {graph} ."]
    assert added == sorted([
        f"{cho} <{_P30081}> <https://d-nb.info/gnd/1153559412> {graph} .",
        f"{cho} <{_HAS_TIMESPAN}> {ts} {graph} .",
        (f"{ts} <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <http://www.europeana.eu/schemas/edm/TimeSpan> "
         f"{graph} ."),
        f'{ts} <http://www.europeana.eu/schemas/edm/begin> "1762-01-01" {graph} .',
        f'{ts} <http://www.europeana.eu/schemas/edm/end> "1762-12-31" {graph} .',
    ])
    assert len(_objects(new["mocho"], _DCT_SPATIAL)) == 2
    assert _ev(info) == {"records_all_unknown": 1, "records_paired": 1, "events_from_view": 1,
                         "by_type/lido00007": 1}


def test_02_ddbedm_and_prov_read_the_record_as_delivered(configs: tuple[Any, ...], lookup: dict[str, str]) -> None:
    record = _fixture(_ASVJ)
    original = copy.deepcopy(record)
    base, _, _ = _run(record, configs, None)
    new, _, _ = _run(record, configs, lookup)
    assert new["ddbedm"] == base["ddbedm"] and new["prov"] == base["prov"]
    assert new["mocho"] != base["mocho"]
    assert any(f"<{_UNKNOWN}>" in line for line in new["ddbedm"])
    derived, _ = _derive(record, lookup)
    assert record == original                          # the input is never changed
    assert derived["Event"][0]["hasType"] == {"resource": _LIDO + "lido00007", "lang": None, "$": ""}


def test_03_23xjvf3i_second_event_has_no_exact_match(configs: tuple[Any, ...], lookup: dict[str, str]) -> None:
    _, _, info = _run(_fixture(_23XJ), configs, lookup)
    assert _ev(info) == {"records_all_unknown": 1, "records_paired": 1, "order_risk_records": 1,
                         "events_from_view": 1, "events_no_exact_match": 1, "by_type/lido00007": 1}
    derived, _ = _derive(_fixture(_23XJ), lookup)
    assert [ev["hasType"]["resource"] for ev in derived["Event"]] == [_LIDO + "lido00007", _UNKNOWN]


# ── 4–9: pairing, eligibility, matching ───────────────────────────────────────────────────────────────

def _two_participants(*values: str) -> dict[str, Any]:
    events = [_event("E1", _UNKNOWN, participants=(_P1,)), _event("E2", _UNKNOWN, participants=(_P2,))]
    cho = {"contributor": [{"resource": _P1, "$": "One"}, {"resource": _P2, "$": "Two"}]}
    return _record(events, _view(*values), cho)


def test_04_value_i_goes_to_event_i(configs: tuple[Any, ...], lookup: dict[str, str]) -> None:
    streams, _, info = _run(_two_participants("Herstellung", "Eigentumswechsel"), configs, lookup)
    assert _objects(streams["mocho"], _P30081) == [_gnd(_P1)]
    assert _gnd(_P2) in _objects(streams["mocho"], _DCT_CONTRIB)
    assert _gnd(_P1) not in _objects(streams["mocho"], _DCT_CONTRIB)
    assert info["event_type_view"]["order_risk_records"] == 1
    _, _, info = _run(_two_participants("Herstellung", "Herstellung"), configs, lookup)
    assert info["event_type_view"]["order_risk_records"] == 0


@pytest.mark.parametrize("events, view, expected", [
    ([_event("E1", _UNKNOWN)], _view("Herstellung", "Gebrauch"), {"pairing_skipped_more": 1}),
    ([_event("E1", _UNKNOWN), _event("E2", _UNKNOWN)], _view("Herstellung"), {"pairing_skipped_fewer": 1}),
    ([_event("E1", _UNKNOWN)], None, {"pairing_skipped_fewer": 1, "pairing_skipped_none": 1}),
], ids=["more", "fewer", "none"])
def test_05_unequal_counts_change_nothing(configs: tuple[Any, ...], lookup: dict[str, str], events: list[Any],
                                          view: dict[str, Any] | None, expected: dict[str, int]) -> None:
    record = _record(events, view)
    base, _, _ = _run(record, configs, None)
    new, _, info = _run(record, configs, lookup)
    assert new == base
    assert _ev(info) == {"records_all_unknown": 1, **expected}


@pytest.mark.parametrize("events", [
    [_event("E1", _LIDO + "lido00007"), _event("E2", _UNKNOWN)],
    [_event("E1")],
    [_event("E1", _UNKNOWN, _LIDO + "lido00007")],
    [_event("E1", _UNKNOWN, "http://example.org/some-type")],
    [_event("E1", _UNKNOWN), "E2"],
], ids=["one_known", "no_hasType", "unknown_and_known", "unknown_and_foreign", "non_dict_entry"])
def test_06_ineligible_records(configs: tuple[Any, ...], lookup: dict[str, str], events: list[Any]) -> None:
    record = _record(events, _view(*["Herstellung"] * len(events)))
    base, _, _ = _run(record, configs, None)
    new, _, info = _run(record, configs, lookup)
    assert new["mocho"] == base["mocho"]
    assert _ev(info) == {}


@pytest.mark.parametrize("has_type", [
    {"resource": _LIDO + "eventType/unspecified_event"},
    {"resource": "https://terminology.lido-schema.org/lido00003"},
    [{"resource": _UNKNOWN}, {"resource": _UNKNOWN}],
    _UNKNOWN,                                           # a plain-string hasType
    [_UNKNOWN],                                         # a str entry
    [{"resource": _UNKNOWN}, {"resource": "  "}],       # an empty resource is skipped
    [{"resource": _UNKNOWN}, {"resource": None}],
], ids=["alias", "https", "twice", "plain_string", "str_entry", "empty_resource", "null_resource"])
def test_07_eligible_forms(lookup: dict[str, str], has_type: Any) -> None:
    derived, ctr = _derive(_record([{"about": "E1", "hasType": has_type}], _view("Herstellung")), lookup)
    assert ctr["records_all_unknown"] == 1 and ctr["events_from_view"] == 1
    assert derived["Event"][0]["hasType"]["resource"] == _LIDO + "lido00007"


def test_07_single_event_dict_is_eligible(lookup: dict[str, str]) -> None:
    derived, ctr = _derive(_record(_event("E1", _UNKNOWN), _view("Herstellung")), lookup)   # type: ignore[arg-type]
    assert ctr["events_from_view"] == 1 and isinstance(derived["Event"], list)


@pytest.mark.parametrize("value, derived_type", [
    (" Herstellung\t", "lido00007"),                   # R1: edge whitespace stripped
    ("\nHerstellung \n", "lido00007"),
    ("Herstellung  der Druckform", None),               # inner spaces stay
    ("Herstellung der Druckform", "lido01089"),
    ("Idee", None),                                     # R2: lido00486 is non-indexing
    ("herstellung", None),
    ("Fund", None),
    ("Unbekanntes Ereignis", None),
])
def test_08_exact_match(lookup: dict[str, str], value: str, derived_type: str | None) -> None:
    derived, ctr = _derive(_record([_event("E1", _UNKNOWN)], _view(value)), lookup)
    assert ctr["records_paired"] == 1
    if derived_type is None:
        assert ctr["events_from_view"] == 0 and ctr["events_no_exact_match"] == 1
        assert derived["Event"][0]["hasType"] == [{"resource": _UNKNOWN}]
    else:
        assert ctr["events_from_view"] == 1 and ctr[f"by_type/{derived_type}"] == 1
        assert derived["Event"][0]["hasType"]["resource"] == _LIDO + derived_type


def test_08_no_match_returns_the_rdf_itself(lookup: dict[str, str]) -> None:
    record = _record([_event("E1", _UNKNOWN)], _view("Unbekanntes Ereignis"))
    derived, _ = _derive(record, lookup)
    assert derived is record["edm"]["RDF"]


def test_09_non_string_content_is_skipped(lookup: dict[str, str]) -> None:
    _, ctr = _derive(_record([_event("E1", _UNKNOWN)], _view(1762)), lookup)
    assert ctr["pairing_skipped_fewer"] == 1 and ctr["pairing_skipped_none"] == 1
    _, ctr = _derive(_record([_event("E1", _UNKNOWN)], _view(1762, "Herstellung")), lookup)
    assert ctr["records_paired"] == 1 and ctr["events_from_view"] == 1


# ── 10–16: what the readers see ───────────────────────────────────────────────────────────────────────

def _timed(value: str, cho: dict[str, Any] | None = None, **event_extra: Any) -> dict[str, Any]:
    event = _event("E1", _UNKNOWN, participants=(_P1,), occuredAt=[{"resource": "TS1"}], **event_extra)
    cho = {"contributor": [{"resource": _P1, "$": "One"}], **(cho or {})}
    return _record([event], _view(value), cho,
                   TimeSpan=[{"about": "TS1", "begin": {"$": "1800-01-01"}, "end": {"$": "1800-12-31"}}])


def test_10_creation_gives_has_creator_and_a_time_span(configs: tuple[Any, ...], lookup: dict[str, str]) -> None:
    base, _, _ = _run(_timed("Geistige Schöpfung"), configs, None)
    streams, _, info = _run(_timed("Geistige Schöpfung"), configs, lookup)
    assert _objects(streams["mocho"], _HAS_CREATOR) == [_gnd(_P1)]
    assert _objects(streams["mocho"], _HAS_TIMESPAN) == [f"_:ts_{_OBJ}_0"]
    assert _objects(base["mocho"], _HAS_TIMESPAN) == []
    assert _ev(info)["by_type/lido00012"] == 1


@pytest.mark.parametrize("value, notation", [("Sammeltätigkeit", "lido00010"), ("Schenkung", "lido00996")])
def test_11_fallback_types_stay_contributor(configs: tuple[Any, ...], lookup: dict[str, str], value: str,
                                            notation: str) -> None:
    base, _, _ = _run(_timed(value), configs, None)
    streams, _, info = _run(_timed(value), configs, lookup)
    assert streams["mocho"] == base["mocho"]
    assert _gnd(_P1) in _objects(streams["mocho"], _DCT_CONTRIB)
    assert _ev(info)[f"by_type/{notation}"] == 1


def test_12_work_level_place_of_origin_and_time_span(configs: tuple[Any, ...], lookup: dict[str, str]) -> None:
    mc, *rest = configs
    work_configs = ({**mc, (_SECTOR7, _MT002): {"use_htype": False, "rdf_type_w": _RDAC_WORK, "rdf_type_m": ""}},
                    *rest)
    record = _timed("Herstellung", {"spatial": [{"resource": _PLACE}]}, happenedAt=[{"resource": _PLACE}])
    base, _, _ = _run(record, work_configs, None)
    streams, dispatch, _ = _run(record, work_configs, lookup)
    assert dispatch["wemi"] == "W"
    assert _objects(streams["mocho"], _P10218) == [_gnd(_PLACE)]
    assert _objects(base["mocho"], _P10218) == []
    assert _objects(streams["mocho"], _HAS_TIMESPAN) == [f"_:ts_{_OBJ}_0"]


def test_13_donor_tiebreak_reads_the_derived_type(configs: tuple[Any, ...], lookup: dict[str, str],
                                                  roles: Any) -> None:
    part = "P" * 32
    name = "Müller, Hans (Stifter)"

    def record(lido: str, values: tuple[str, ...]) -> dict[str, Any]:
        return _record([_event("E" * 32, _LIDO + lido, participants=(part,))], _view(*values),
                       {"creator": [{"resource": _P1, "$": name}], "hasMet": {"resource": "E" * 32}},
                       Agent=[{"about": part, "prefLabel": [{"$": "Müller, Hans"}]}])

    delivered, _, d_info = _run(record("lido00001", ()), configs, None, role_lookup=roles)
    derived, _, v_info = _run(record("lido00003", ("Eigentumswechsel",)), configs, lookup, role_lookup=roles)
    assert MOCHO_NS + "hasFormerOwner" in {line.split(" ", 2)[1][1:-1] for line in derived["mocho"]}
    assert derived["mocho"] == delivered["mocho"]
    assert v_info["agent_roles"]["dispatch"] == d_info["agent_roles"]["dispatch"]


def test_14_same_value_in_two_usage_groups_counts_twice(lookup: dict[str, str]) -> None:
    field = {"id": VIEW_FIELD_EREIGNIS, "value": [{"content": "Herstellung"}]}
    view = {"item": {"fields": [{"usage": "display", "field": [field]}, {"usage": "index", "field": [field]}]}}
    _, ctr = _derive(_record([_event("E1", _UNKNOWN)], view), lookup)
    assert ctr["pairing_skipped_more"] == 1


def test_15_duplicate_event_entries_count_as_two(lookup: dict[str, str]) -> None:
    events = [_event("E1", _UNKNOWN), _event("E1", _UNKNOWN)]
    _, ctr = _derive(_record(events, _view("Herstellung")), lookup)
    assert ctr["pairing_skipped_fewer"] == 1
    _, ctr = _derive(_record(events, _view("Herstellung", "Herstellung")), lookup)
    assert ctr["records_paired"] == 1 and ctr["events_from_view"] == 2


def test_16_side_counters_on_asvjmb4f(configs: tuple[Any, ...], lookup: dict[str, str]) -> None:
    """The contributor_event keys count types per value (none / types_1 / ...), so lido00003 → lido00007 keeps
    them; the move from the fallback to the specific property shows in preds_all."""
    _, _, base = _run(_fixture(_ASVJ), configs, None)
    _, _, new = _run(_fixture(_ASVJ), configs, lookup)
    assert new["timespan"]["nodes_written"] == base["timespan"]["nodes_written"] + 1
    assert new["contributor_event"] == base["contributor_event"]
    assert (base["mocho_preds_all"]["dcterms:contributor"], new["mocho_preds_all"]["dcterms:contributor"]) == (1, 0)
    assert (base["mocho_preds_all"]["rdam:object/P30081"], new["mocho_preds_all"]["rdam:object/P30081"]) == (0, 1)


# ── 17: view_field_values ─────────────────────────────────────────────────────────────────────────────

def test_17_view_field_values_order_repeats_and_skips() -> None:
    view = {"item": {"fields": [
        {"usage": "display", "field": [
            {"id": VIEW_FIELD_EREIGNIS, "value": [{"content": "A"}, {"content": " "}, {"content": None}]},
            {"id": "other", "value": [{"content": "X"}]},
            {"id": VIEW_FIELD_EREIGNIS, "value": [{"content": 3}, {"content": " B "}, "not a dict"]},
        ]},
        "not a group",
        {"usage": "index", "field": {"id": VIEW_FIELD_EREIGNIS, "value": {"content": "A"}}},
    ]}}
    assert view_field_values(view, VIEW_FIELD_EREIGNIS) == ["A", "B", "A"]
    assert view_field_values(None, VIEW_FIELD_EREIGNIS) == []
    assert view_field_values({"item": "x"}, VIEW_FIELD_EREIGNIS) == []


# ── 18: the lookup ────────────────────────────────────────────────────────────────────────────────────

def test_18_lookup_rows_follow_the_reference(lookup: dict[str, str]) -> None:
    reference = make_ereignis_lookup.read_reference(_REFERENCE)
    by_uri = {r["uri"]: r for r in reference}
    for label, uri in lookup.items():
        assert by_uri[uri]["label_de"] == label
    excluded = {r["uri"] for r in reference if r["notation"] in make_ereignis_lookup.NON_INDEXING}
    expected = {r["uri"] for r in reference if r["label_de"].strip()} - excluded - LIDO_UNKNOWN_EVENT_TYPES
    assert set(lookup.values()) == expected
    assert len(set(lookup.values())) == len(lookup)
    assert not set(lookup.values()) & (excluded | LIDO_UNKNOWN_EVENT_TYPES)


def test_18_generator_reproduces_the_committed_file() -> None:
    assert make_ereignis_lookup.main(["--check"]) == 0


def test_18_generator_fails_on_a_changed_non_indexing_set() -> None:
    reference = make_ereignis_lookup.read_reference(_REFERENCE)
    changed = [dict(r) for r in reference]
    for row in changed:
        if row["notation"] == "lido00007":
            row["definition_en"] += " A non-indexing concept."
    with pytest.raises(ValueError, match="non-indexing"):
        make_ereignis_lookup.lookup_rows(changed)


def test_18_generator_refuses_to_overwrite(tmp_path: Path) -> None:
    out = tmp_path / "lookup.csv"
    out.write_text("x\n", encoding="utf-8")
    assert make_ereignis_lookup.main(["--out", str(out)]) == 1
    assert out.read_text(encoding="utf-8") == "x\n"
    assert make_ereignis_lookup.main(["--out", str(out), "--force"]) == 0
    assert out.read_text(encoding="utf-8") == DEFAULT_EREIGNIS.read_text(encoding="utf-8")


def _write_csv(path: Path, rows: list[list[str]]) -> Path:
    with open(path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)
    return path


@pytest.mark.parametrize("rows, message", [
    ([["label", "resource"], ["A", _LIDO + "lido00007"], ["A", _LIDO + "lido00012"]], "duplicate label"),
    ([["label"], ["A"]], "missing column"),
    ([["label", "resource"], ["Unbekanntes Ereignis", _UNKNOWN]], "unknown event type"),
    ([["label", "resource"], ["", _LIDO + "lido00007"]], "empty label"),
])
def test_18_loader_rejects_bad_files(tmp_path: Path, rows: list[list[str]], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        load_ereignis_event_types(_write_csv(tmp_path / "bad.csv", rows))


def test_18_loader_missing_file(tmp_path: Path) -> None:
    with pytest.raises(OSError):
        load_ereignis_event_types(tmp_path / "missing.csv")


# ── 19–20: stats ──────────────────────────────────────────────────────────────────────────────────────

def test_19_nest_keeps_zeros_and_by_type() -> None:
    nested = nest_event_type_view_counts(Counter({"records_paired": 2, "by_type/lido00007": 3}))
    assert list(nested) == [*EVENT_TYPE_VIEW_KEYS, "by_type"]
    assert nested["records_paired"] == 2 and nested["records_all_unknown"] == 0
    assert nested["by_type"] == {"lido00007": 3}


def test_19_merge_sums_shards(tmp_path: Path) -> None:
    def shard(name: str, records: dict[str, Any]) -> Path:
        path = tmp_path / name
        path.write_text(json.dumps({"run": {}, "records": records}), encoding="utf-8")
        return path

    one = nest_event_type_view_counts(Counter({"records_paired": 2, "by_type/lido00007": 3}))
    two = nest_event_type_view_counts(Counter({"records_paired": 1, "by_type/lido00007": 1, "by_type/lido00012": 1}))
    merged = _merge_stats([shard("a.json", {"event_type_view": one}), shard("b.json", {"event_type_view": two}),
                           shard("c.json", {})])["records"]["event_type_view"]
    assert merged["records_paired"] == 3 and merged["events_from_view"] == 0
    assert merged["by_type"] == {"lido00007": 4, "lido00012": 1}


def test_20_no_lookup_runs_no_derivation(configs: tuple[Any, ...]) -> None:
    _, _, info = _run(_fixture(_ASVJ), configs, None)
    assert _ev(info) == {}
