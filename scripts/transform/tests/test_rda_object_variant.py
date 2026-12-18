"""Tests for RDA object variants on IRI objects in graph/mocho (sprint-01 draft 28, gemea #31; cls-D30).

Spec: sprint-01 draft 28 (test numbers below follow it).
"""

from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from transform.agent_roles import load_role_lookup
from transform.constants import (
    CONFIG_DIR,
    DEFAULT_EREIGNIS,
    DEFAULT_ROLE_LOOKUP,
    GRAPH_MOCHO,
    MOCHO_NS,
)
from transform.emitters import emit_mocho_triples, rda_object_variant
from transform.loaders import (
    load_audio_type2class,
    load_class_prop_alignment,
    load_ereignis_event_types,
    load_htype_map,
    load_lido_event_types,
    load_mediatype_class,
)
from transform.transform import transform_record

_FIXTURES = Path(__file__).parent / "fixtures"
_RDA = "http://rdaregistry.info/Elements/"
_LIDO = "http://terminology.lido-schema.org/"
_OBJ = "C" * 32
_PARENT = "D" * 32
_CHO = f"https://gemea.ise.fiz-karlsruhe.de/mocho/{_OBJ}"
_DDB_ITEM = "http://www.deutsche-digitale-bibliothek.de/item/"
_GND = "http://d-nb.info/gnd/118540238"
_GND_HTTPS = "https://d-nb.info/gnd/118540238"
_PLACE = "http://d-nb.info/gnd/4066009-6"
_SECTOR2 = "http://ddb.vocnet.org/sparte/sparte002"
_MT003 = "http://ddb.vocnet.org/medientyp/mt003"
_RDAC_WORK = _RDA + "c/C10001"   # rdac:C10001 "Work"
_DCT_CONTRIB = "http://purl.org/dc/terms/contributor"
_DC_CONTRIB = "http://purl.org/dc/elements/1.1/contributor"
_RICO_INCLUDED = "https://www.ica.org/standards/RiC/ontology#isDirectlyIncludedIn"
_CANONICAL_RE = re.compile(r"^<http://rdaregistry\.info/Elements/[waemi]/P\d+>$")


@pytest.fixture(scope="module")
def configs() -> tuple[Any, ...]:
    return (
        load_mediatype_class(CONFIG_DIR / "lookup_mediatype_class.csv"),
        load_htype_map(CONFIG_DIR / "lookup_htype_doco_rico.csv"),
        load_audio_type2class(CONFIG_DIR / "audio_type2class.json"),
        load_class_prop_alignment(CONFIG_DIR / "lookup_class_prop_alignment.csv"),
        load_lido_event_types(CONFIG_DIR / "lido_event_types.csv"),
    )


def _record(cho: dict[str, Any], events: list[dict[str, Any]] | None = None,
            view: dict[str, Any] | None = None, **rdf_extra: Any) -> dict[str, Any]:
    """Sector 2 + mt003 → rdac:C10007 "Manifestation"."""
    rdf: dict[str, Any] = {"ProvidedCHO": {"about": _DDB_ITEM + _OBJ, **cho},
                           "Concept": [{"about": _MT003}, {"about": _SECTOR2}], **rdf_extra}
    if events:
        rdf["Event"] = events
    record: dict[str, Any] = {"edm": {"RDF": rdf}}
    if view is not None:
        record["view"] = view
    return record


def _event(lido: str, *participants: str, about: str = "E" * 32) -> dict[str, Any]:
    return {"about": about, "hasType": {"resource": _LIDO + lido},
            "P11_had_participant": [{"resource": p} for p in participants]}


def _run(record: dict[str, Any], configs: tuple[Any, ...], roles: Any = None,
         ereignis: dict[str, str] | None = None) -> tuple[list[str], dict[str, Any], dict[str, Any]]:
    mc, ht, at, cpa, lido = configs
    streams, _werk, dispatch, pred_info = transform_record(copy.deepcopy(record), None, mc, ht, at, cpa, lido,
                                                           role_lookup=roles, ereignis_lookup=ereignis)
    return streams.get("mocho", []), dispatch, pred_info


def _pairs(lines: list[str], subject: str = _CHO) -> list[tuple[str, str]]:
    """(predicate, object) of the lines whose subject is the record's object."""
    out = []
    for line in lines:
        s, p, rest = line.split(" ", 2)
        if s == f"<{subject}>":
            out.append((p[1:-1], rest.rsplit(" <", 1)[0]))
    return sorted(out)


def _canonical_with_iri(lines: list[str]) -> list[str]:
    return [line for line in lines
            if _CANONICAL_RE.match(line.split(" ", 2)[1]) and line.split(" ", 2)[2].startswith("<")]


# ── 1: the pure function ──────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("pred, expected", [
    (_RDA + "m/P30020", _RDA + "m/object/P30020"),
    (_RDA + "w/P10065", _RDA + "w/object/P10065"),
    (_RDA + "e/P20330", _RDA + "e/object/P20330"),
    (_RDA + "a/P50111", _RDA + "a/object/P50111"),
    (_RDA + "m/object/P30083", _RDA + "m/object/P30083"),
    (_RDA + "m/datatype/P30020", _RDA + "m/datatype/P30020"),
    (_RDA + "c/C10007", _RDA + "c/C10007"),
    ("http://purl.org/dc/elements/1.1/title", "http://purl.org/dc/elements/1.1/title"),
    (MOCHO_NS + "hasCreator", MOCHO_NS + "hasCreator"),
    ("https://rdaregistry.info/Elements/m/P30020", "https://rdaregistry.info/Elements/m/P30020"),
    (_RDA + "m/P30020x", _RDA + "m/P30020x"),
])
def test_01_rda_object_variant_pure(pred: str, expected: str) -> None:
    assert rda_object_variant(pred) == expected


# ── 2–3: isPartOf ─────────────────────────────────────────────────────────────────────────────────────

def test_02_ispartof_iri_gets_object_variant(configs: tuple[Any, ...]) -> None:
    lines, dispatch, _ = _run(_record({"isPartOf": [{"resource": _DDB_ITEM + _PARENT}]}), configs)
    assert (_RDA + "m/object/P30020", f"<{_DDB_ITEM}{_PARENT}>") in _pairs(lines)
    assert not any(p == _RDA + "m/P30020" for p, _ in _pairs(lines))
    assert dispatch["rda_object_variant"] == 1


def test_02_rico_record_keeps_is_directly_included_in(configs: tuple[Any, ...]) -> None:
    mc, ht, at, cpa, lido = configs
    rdf = {"ProvidedCHO": {"about": _DDB_ITEM + _OBJ, "hierarchyType": "htype_034",
                           "isPartOf": [{"resource": _DDB_ITEM + _PARENT}]},
           "PhysicalThing": [{"about": _DDB_ITEM + _PARENT, "hierarchyType": "htype_031"}]}
    lines, _, _, flags = emit_mocho_triples(rdf, _CHO, _DDB_ITEM + _OBJ, "http://ddb.vocnet.org/sparte/sparte001",
                                            _MT003, mc, ht, at, cpa, lido, GRAPH_MOCHO)
    assert (_RICO_INCLUDED, f"<{_DDB_ITEM}{_PARENT}>") in _pairs(lines)
    assert flags["rda_object_variant"] == 0


def test_03_ispartof_literal_view_field_unchanged(configs: tuple[Any, ...]) -> None:
    view = {"item": {"fields": [{"usage": "display", "field": [
        {"id": "flex_bibl_004", "value": [{"content": "Goethes Werke"}]}]}]}}
    lines, dispatch, _ = _run(_record({}, view=view), configs)
    assert (_RDA + "m/datatype/P30020", '"Goethes Werke"') in _pairs(lines)
    assert dispatch["rda_object_variant"] == 0


# ── 4–6c: contributors, roles, reroutes, Work level, tracked predicates ──────────────────────────────

def _contributor(lido: str, name: str = "Goethe") -> dict[str, Any]:
    return _record({"contributor": [{"resource": _GND, "$": name}], "hasMet": {"resource": "E" * 32}},
                   [_event(lido, _GND)])


def test_04_production_event_contributor(configs: tuple[Any, ...]) -> None:
    lines, dispatch, _ = _run(_contributor("lido00007"), configs)
    assert (_RDA + "m/object/P30081", f"<{_GND_HTTPS}>") in _pairs(lines)
    assert dispatch["rda_object_variant"] == 1


def test_05_publication_event_contributor(configs: tuple[Any, ...]) -> None:
    lines, _, _ = _run(_contributor("lido00228"), configs)
    assert (_RDA + "m/object/P30083", f"<{_GND_HTTPS}>") in _pairs(lines)
    assert _canonical_with_iri(lines) == []


def test_06_role_with_the_same_property_is_no_conflict(configs: tuple[Any, ...]) -> None:
    roles = load_role_lookup(DEFAULT_ROLE_LOOKUP)
    lines, dispatch, info = _run(_contributor("lido00228", "Goethe (Verlag)"), configs, roles=roles)
    assert [p for p, o in _pairs(lines) if o == f"<{_GND_HTTPS}>"].count(_RDA + "m/object/P30083") == 1
    pairs = info["agent_roles"]["dispatch"]
    assert pairs and all(key[3] == _RDA + "m/object/P30083" and key[4] is False for key in pairs)
    assert dispatch["rda_object_variant"] == 0     # the event line is skipped: the role line is written


def test_06a_reroute_counter_counts_only_dc_reroutes(configs: tuple[Any, ...]) -> None:
    other = "http://d-nb.info/gnd/118607626"
    record = _record({"contributor": [{"resource": _GND, "$": "Goethe"}, {"resource": other, "$": "Schiller"}],
                      "hasMet": {"resource": "E" * 32}}, [_event("lido00007", _GND)])
    lines, dispatch, _ = _run(record, configs)
    assert dict(dispatch["dc_agent_iri_rerouted"]) == {_DC_CONTRIB: 1}
    assert (_DCT_CONTRIB, "<https://d-nb.info/gnd/118607626>") in _pairs(lines)
    assert dispatch["rda_object_variant"] == 1


def test_06b_work_level_paths_get_object_variants(configs: tuple[Any, ...]) -> None:
    mc, ht, at, cpa, lido = configs
    work = ({**mc, (_SECTOR2, _MT003): {"use_htype": False, "rdf_type_w": _RDAC_WORK, "rdf_type_m": ""}},
            ht, at, cpa, lido)
    event = {**_event("lido00012", _GND), "happenedAt": [{"resource": _PLACE}]}
    record = _record({"creator": [{"resource": _GND, "$": "Goethe"}],
                      "contributor": [{"resource": _GND, "$": "Goethe"}],
                      "spatial": [{"resource": _PLACE}],
                      "isPartOf": [{"resource": _DDB_ITEM + _PARENT}],
                      "hasMet": {"resource": "E" * 32}}, [event])
    lines, dispatch, _ = _run(record, work)
    assert dispatch["wemi"] == "W"
    pairs = _pairs(lines)
    assert (_RDA + "w/object/P10065", f"<{_GND_HTTPS}>") in pairs            # creator Track 1
    assert (_RDA + "w/object/P10218", "<https://d-nb.info/gnd/4066009-6>") in pairs   # place branch
    assert (_RDA + "w/object/P10019", f"<{_DDB_ITEM}{_PARENT}>") in pairs   # isPartOf
    assert _canonical_with_iri(lines) == []
    # counted per line the emitters write, before the tgdk-D26 GND pass: creator Track 1 and the contributor event
    # both write object/P10065 for this agent, and the pass drops the copy (as it did for the canonical lines)
    assert dispatch["rda_object_variant"] == 4
    assert dispatch["gnd_scheme_duplicate_dropped"] == 1
    assert sum(1 for p, o in pairs if "/object/" in p and o.startswith("<")) == 3


def test_06c_tracked_predicates_are_variants(configs: tuple[Any, ...]) -> None:
    _, _, info = _run(_record({"isPartOf": [{"resource": _DDB_ITEM + _PARENT}]}), configs)
    assert info["mocho_preds_all"]["rdam:object/P30020"] == 1
    assert "rdam:P30020" not in info["mocho_preds_all"]


# ── 7–8: literals, and no canonical RDA property with an IRI object anywhere ─────────────────────────

def test_07_literal_title_keeps_the_canonical_iri(configs: tuple[Any, ...]) -> None:
    lines, _, _ = _run(_record({"title": [{"$": "Faust"}]}), configs)
    assert (_RDA + "m/P30134", '"Faust"') in _pairs(lines)


@pytest.mark.parametrize("fixture", sorted(p.name for p in _FIXTURES.glob("event_type_view_*.json"))
                         + sorted(p.name for p in _FIXTURES.glob("event08_*.json")))
def test_08_no_canonical_rda_with_iri_object(configs: tuple[Any, ...], fixture: str) -> None:
    with open(_FIXTURES / fixture, encoding="utf-8") as fh:
        record = json.load(fh)
    lines, _, _ = _run(record, configs, roles=load_role_lookup(DEFAULT_ROLE_LOOKUP),
                       ereignis=load_ereignis_event_types(DEFAULT_EREIGNIS))
    assert _canonical_with_iri(lines) == []
