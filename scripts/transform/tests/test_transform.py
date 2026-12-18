"""
Purpose:    Unit tests for the transform package.
Usage:      pytest scripts/transform/tests/ -q
Deps:       pytest
Assumes:    Run from the gemea project root.
"""

from __future__ import annotations

import copy
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

# ── Package import ────────────────────────────────────────────────────────────
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # adds scripts/ to sys.path

from transform.constants import (
    _HTYPE_PREFIX,
    _MOCHO_SKIP,
    CONFIG_DIR,
    DDB_BASE,
    EDM_HAS_TYPE,
    EDM_NS,
    GRAPH_MOCHO,
    GRAPH_PROV,
    MOCHO_HIERARCHY_TYPE,
    MOCHO_NS,
    OWL_SAMEAS,
    RDF_TYPE,
)
from transform.emitters import (
    emit_aggregation_triples,
    emit_contributor_triples,
    emit_creator_triples,
    emit_current_location_triples,
    emit_ddbedm_triples,
    emit_hastype_triples,
    emit_mocho_triples,
    emit_object_timespans,
    emit_place_stubs,
    emit_prov_triples,
    emit_subject_triples,
    rda_object_variant,
    retype_entities,
    werk_staging_row,
)
from transform.loaders import (
    default_schema_tokens,
    load_audio_type2class,
    load_htype_map,
    load_mediatype_class,
)
from transform.transform import transform_record
from transform.utils import (
    URI_BLANK_RULES,
    _escape_literal,
    build_bare_id_index,
    build_mocho_id_index,
    canonical_gnd,
    coerce_list,
    coord_to_nt_obj,
    expand_obj_nt,
    get_object_id,
    make_nq,
    mint_bare_id,
    mint_cho_uri,
    nest_timespan_counts,
    normalize_date,
    object_id_from_rdf,
    resource_uris,
    split_uri_value,
    value_to_nt_obj,
)

TOKENS = default_schema_tokens()

# Config table paths
_CONFIG = CONFIG_DIR


# ── Helpers ───────────────────────────────────────────────────────────────────

def _rdf_types(lines: list[str]) -> set[str]:
    """Extract the object IRIs from all rdf:type triples in a list of N-Quads lines."""
    rdf_type = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
    result: set[str] = set()
    for line in lines:
        parts = line.split()
        if len(parts) >= 4 and f"<{rdf_type}>" in parts[1]:
            obj = parts[2].strip("<>")
            result.add(obj)
    return result


def _predicates(lines: list[str]) -> set[str]:
    result: set[str] = set()
    for line in lines:
        parts = line.split()
        if len(parts) >= 4:
            result.add(parts[1].strip("<>"))
    return result


def _load_configs():
    mc_map = load_mediatype_class(_CONFIG / "lookup_mediatype_class.csv")
    ht_map = load_htype_map(_CONFIG / "lookup_htype_doco_rico.csv")
    return mc_map, ht_map


# ── normalize_date ────────────────────────────────────────────────────────────

class TestNormalizeDate:
    def test_compact_yyyymmdd(self):
        assert normalize_date("19870315") == ["1987-03-15"]

    def test_iso_interval(self):
        result = normalize_date("1900/1950")
        assert result == ["1900", "1950"]

    def test_passthrough(self):
        assert normalize_date("ca. 1900") == ["ca. 1900"]

    def test_iso_already(self):
        assert normalize_date("2026-05-01") == ["2026-05-01"]


# ── mint_bare_id ──────────────────────────────────────────────────────────────

class TestMintBareId:
    _id = "A" * 32

    def test_providedcho_bare_id(self):
        result = mint_bare_id("ProvidedCHO", self._id)
        assert result == f"http://www.deutsche-digitale-bibliothek.de/item/{self._id}"

    def test_other_entity_bare_id(self):
        result = mint_bare_id("Agent", self._id)
        assert result == f"urn:ddbedm:{self._id}"

    def test_full_uri_passthrough(self):
        uri = "http://d-nb.info/gnd/1234567"
        assert mint_bare_id("Agent", uri) == uri

    def test_urn_passthrough(self):
        urn = "urn:ddbedm:12345"
        assert mint_bare_id("Agent", urn) == urn


# ── value_to_nt_obj ───────────────────────────────────────────────────────────

class TestValueToNtObj:
    def test_string(self):
        assert value_to_nt_obj("hello") == ['"hello"']

    def test_empty_string(self):
        assert value_to_nt_obj("") == []

    def test_none(self):
        assert value_to_nt_obj(None) == []

    def test_resource_dict(self):
        assert value_to_nt_obj({"resource": "http://example.org/"}) == ["<http://example.org/>"]

    def test_lang_dict(self):
        result = value_to_nt_obj({"$": "Faust", "lang": "de"})
        assert result == ['"Faust"@de']

    def test_no_lang_dict(self):
        result = value_to_nt_obj({"$": "Faust", "lang": None})
        assert result == ['"Faust"']

    def test_list_flattened(self):
        result = value_to_nt_obj([{"$": "A", "lang": "de"}, {"$": "B", "lang": "en"}])
        assert '"A"@de' in result and '"B"@en' in result

    def test_escape_quotes(self):
        result = value_to_nt_obj('say "hi"')
        assert result == ['"say \\"hi\\""']

    def test_escape_newlines(self):
        result = value_to_nt_obj("line1\nline2\r\nline3")
        assert result == ['"line1\\nline2\\r\\nline3"']


# ── get_object_id ─────────────────────────────────────────────────────────────

class TestGetObjectId:
    _id = "B" * 32

    def test_full_url(self):
        record = {"edm": {"RDF": {"ProvidedCHO": {"about": f"http://www.deutsche-digitale-bibliothek.de/item/{self._id}"}}}}
        assert get_object_id(record) == self._id

    def test_bare_id(self):
        record = {"edm": {"RDF": {"ProvidedCHO": {"about": self._id}}}}
        assert get_object_id(record) == self._id

    def test_missing_about(self):
        record = {"edm": {"RDF": {"ProvidedCHO": {}}}}
        assert get_object_id(record) is None

    def test_missing_cho(self):
        record = {"edm": {"RDF": {}}}
        assert get_object_id(record) is None


# ── retype_entities ───────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def configs():
    return _load_configs()


_SPARTE001 = "http://ddb.vocnet.org/sparte/sparte001"
_SPARTE002 = "http://ddb.vocnet.org/sparte/sparte002"
_SPARTE003 = "http://ddb.vocnet.org/sparte/sparte003"
_MT001     = "http://ddb.vocnet.org/medientyp/mt001"
_MT002     = "http://ddb.vocnet.org/medientyp/mt002"
_MT003     = "http://ddb.vocnet.org/medientyp/mt003"
_MT007     = "http://ddb.vocnet.org/medientyp/mt007"
_DDB_HIERARCHY_TYPE_NT = "<http://www.deutsche-digitale-bibliothek.de/edm/hierarchyType>"


class TestRetypeEntities:
    _cho_nt = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "C" * 32 + ">"

    def _call(self, sector, mediatype, htype, configs, dctype_vals=None):
        mc_map, ht_map = configs
        return retype_entities(
            sector, mediatype, htype, dctype_vals or [],
            self._cho_nt, mc_map, ht_map, {}, GRAPH_MOCHO,
        )

    def test_sparte004_mt003_no_htype_fallback(self, configs):
        """sparte004/mt003 use_htype=True; no htype → fixed M class rdac:C10007."""
        _SPARTE004 = "http://ddb.vocnet.org/sparte/sparte004"
        lines, target_class, wemi, _flags = self._call(_SPARTE004, _MT003, None, configs)
        types = _rdf_types(lines)
        assert "http://rdaregistry.info/Elements/c/C10007" in types
        assert wemi == "M"

    def test_sparte001_mt003_htype021(self, configs):
        """sparte001/mt003 use_htype=True; htype_021 → rdac:C10007 from htype (no rdac:C10001, D30), mocho:Manifestation added."""
        lines, target_class, wemi, _flags = self._call(_SPARTE001, _MT003, "htype_021", configs)
        types = _rdf_types(lines)
        assert "http://rdaregistry.info/Elements/c/C10001" not in types
        assert "http://rdaregistry.info/Elements/c/C10007" in types
        assert "https://w3id.org/mocho#Manifestation" in types
        assert wemi == "M"
        assert any(MOCHO_HIERARCHY_TYPE in l and f"{_HTYPE_PREFIX}ht021" in l for l in lines)

    # ── D30: library CHOs are Manifestations only; Work via Werk linking ──────

    _C10001 = "http://rdaregistry.info/Elements/c/C10001"
    _C10007 = "http://rdaregistry.info/Elements/c/C10007"

    @pytest.mark.parametrize("htype", ["htype_007", "htype_020", "htype_021"])
    def test_library_text_band_monograph_multivolume_are_manifestation_only(self, configs, htype):
        lines, _, wemi, flags = self._call(_SPARTE002, _MT003, htype, configs)

        types = _rdf_types(lines)
        assert self._C10007 in types
        assert self._C10001 not in types
        assert wemi == "M"
        assert flags["htype_used"] and not flags["fallback"]

    def test_library_band_has_no_doco_type(self, configs):
        """cls-D05 (gemea #26): DoCO retired; the kind of part stays in mocho:hierarchyType."""
        lines, *_ = self._call(_SPARTE002, _MT003, "htype_007", configs)

        assert _rdf_types(lines) == {self._C10007}
        assert any(f"<{MOCHO_HIERARCHY_TYPE}>" in l and f"<{_HTYPE_PREFIX}ht007>" in l for l in lines)

    def test_library_chapter_is_rdac_manifestation_with_hierarchy_type(self, configs):
        lines, *_ = self._call(_SPARTE002, _MT003, "htype_018", configs)

        assert _rdf_types(lines) == {self._C10007}
        assert any(f"<{MOCHO_HIERARCHY_TYPE}>" in l and f"<{_HTYPE_PREFIX}ht018>" in l for l in lines)
        assert not any("purl.org/spar/doco/" in l for l in lines)

    def test_library_text_without_htype_is_rdac_manifestation_not_d9(self, configs):
        lines, _, _, flags = self._call(_SPARTE002, _MT003, None, configs)

        assert _rdf_types(lines) == {self._C10007}
        assert not flags["fallback"]

    def test_no_rdf_type_triple_emitted_twice(self, configs):
        lines, *_ = self._call(_SPARTE002, _MT003, "htype_021", configs)

        type_lines = [l for l in lines if "rdf-syntax-ns#type>" in l]
        assert len(type_lines) == len(set(type_lines))

    def test_music_htype_keeps_domain_work_class(self, configs):
        lines, *_ = self._call(_SPARTE002, _MT003, "htype_022", configs)

        types = _rdf_types(lines)
        assert "http://purl.org/ontology/mo/MusicalWork" in types
        assert self._C10001 not in types

    @pytest.mark.parametrize("sector, htype", [(_SPARTE002, "htype_007"), (_SPARTE002, "htype_018"), (_SPARTE001, "htype_026")])
    def test_library_parts_are_rdac_manifestation_without_doco(self, configs, sector, htype):
        """Former DoCO rows (Band, Kapitel, Text): rdac:C10007 is the primary class and no DoCO type is written."""
        lines, target_class, wemi, _ = self._call(sector, _MT003, htype, configs)

        assert target_class == self._C10007
        assert wemi == "M"
        assert not any(t.startswith("http://purl.org/spar/doco/") for t in _rdf_types(lines))

    def test_illustration_is_manifestation_only(self, configs):
        """htype_015 keeps rdac:C10007 only; the retired image Work class is gone (cls-D49, gemea #44)."""
        lines, *_ = self._call(_SPARTE002, _MT003, "htype_015", configs)

        assert _rdf_types(lines) == {self._C10007}

    def test_htype_emitted_as_iri(self, configs):
        """htype_code emits vocnet IRI in ht-prefix form (ht042, not htype_042)."""
        lines, _, _, _ = self._call(_SPARTE001, _MT003, "htype_042", configs)
        assert any(MOCHO_HIERARCHY_TYPE in l and f"{_HTYPE_PREFIX}ht042" in l for l in lines)
        assert not any(f"{_HTYPE_PREFIX}htype_042" in l for l in lines)

    def test_no_htype_no_hierarchy_type_triple(self, configs):
        """No htype_code → mocho:hierarchyType triple must not appear."""
        lines, _, _, _ = self._call(_SPARTE001, _MT003, None, configs)
        assert not any(MOCHO_HIERARCHY_TYPE in l for l in lines)

    def test_sparte003_mt001_fixed(self, configs):
        """sparte003/mt001 use_htype=False → aco:AudioManifestation only (retired Work class removed, cls-D22)."""
        lines, target_class, wemi, _flags = self._call(_SPARTE003, _MT001, None, configs)
        assert _rdf_types(lines) == {"https://w3id.org/ac-ontology/aco#AudioManifestation"}

    def test_mt007_guard_does_not_add_types_here(self, configs):
        """retype_entities itself doesn't know about mt007; caller guards. Falls back to mocho:Manifestation."""
        lines, target_class, wemi, _flags = self._call(_SPARTE001, _MT007, None, configs)
        assert target_class != ""  # always returns something

    def test_unknown_sector_mediatype_fallback(self, configs):
        """Unknown (sector, mediatype) → ('any','any') D9 fallback mocho:Manifestation."""
        lines, target_class, wemi, _flags = self._call("any", "any", None, configs)
        types = _rdf_types(lines)
        assert MOCHO_NS + "Manifestation" in types
        assert target_class == MOCHO_NS + "Manifestation"

    def test_multi_htype_emits_two_triples(self, configs):
        """Space-separated hierarchyType emits one mocho:hierarchyType triple per code."""
        lines, _, _, _ = self._call(_SPARTE001, _MT003, "htype_007 htype_020", configs)
        htype_lines = [l for l in lines if MOCHO_HIERARCHY_TYPE in l]
        assert len(htype_lines) == 2
        assert any(f"{_HTYPE_PREFIX}ht007" in l for l in htype_lines)
        assert any(f"{_HTYPE_PREFIX}ht020" in l for l in htype_lines)

    def test_multi_htype_no_space_in_iri(self, configs):
        """No emitted IRI may contain a space (guard against raw multi-value passthrough)."""
        lines, _, _, _ = self._call(_SPARTE001, _MT003, "htype_007 htype_020", configs)
        for l in lines:
            if MOCHO_HIERARCHY_TYPE in l:
                obj_token = l.split()[2]  # "<http://...>" — whitespace-split is safe for IRI objects
                assert " " not in obj_token

    def _htype_lines(self, htype: str, configs: tuple[dict[Any, Any], dict[Any, Any]]) -> list[str]:
        """mocho lines of a sparte002/mt003 record with this hierarchyType (typed twin of _call)."""
        mc_map, ht_map = configs
        lines, *_ = retype_entities(_SPARTE002, _MT003, htype, [], self._cho_nt, mc_map, ht_map, {}, GRAPH_MOCHO)
        return lines

    def test_multi_htype_dispatch_uses_first_code(self, configs: tuple[dict[Any, Any], dict[Any, Any]]) -> None:
        """Both codes are emitted; with DoCO retired both orders give the same class (cls-D05)."""
        lines_007_first = self._htype_lines("htype_007 htype_020", configs)
        lines_020_first = self._htype_lines("htype_020 htype_007", configs)

        assert _rdf_types(lines_007_first) == _rdf_types(lines_020_first) == {"http://rdaregistry.info/Elements/c/C10007"}
        for lines in (lines_007_first, lines_020_first):
            objs = {l.split()[2] for l in lines if f"<{MOCHO_HIERARCHY_TYPE}>" in l}
            assert objs == {f"<{_HTYPE_PREFIX}ht007>", f"<{_HTYPE_PREFIX}ht020>"}

    def test_htype_018_emitted_as_vocnet_iri(self, configs: tuple[dict[Any, Any], dict[Any, Any]]) -> None:
        """htype_018 → <cho> mocho:hierarchyType <http://ddb.vocnet.org/hierarchietyp/ht018> (gemea #25)."""
        lines = self._htype_lines("htype_018", configs)

        assert f"{self._cho_nt} <{MOCHO_HIERARCHY_TYPE}> <http://ddb.vocnet.org/hierarchietyp/ht018> <{GRAPH_MOCHO}> ." in lines
        assert MOCHO_HIERARCHY_TYPE == "https://w3id.org/mocho#hierarchyType"

    def test_ddb_hierarchy_type_not_written(self, configs: tuple[dict[Any, Any], dict[Any, Any]]) -> None:
        """The DDB-EDM datatype property ddb:hierarchyType never carries the vocnet IRI (gemea #25)."""
        lines = self._htype_lines("htype_007 htype_020", configs)

        assert not any(_DDB_HIERARCHY_TYPE_NT in l for l in lines)

    def test_mt001_group_a_emits_musical_manifestation_only(self, configs):
        """mt001 + group A dc:type (Schallplatte) → mo:MusicalManifestation only; the ProvidedCHO stays at M (D16)."""
        mc_map, ht_map = configs
        _SPARTE005 = "http://ddb.vocnet.org/sparte/sparte005"
        audio_map  = load_audio_type2class(_CONFIG / "audio_type2class.json")
        dctype_vals = [{"$": "Schallplatte"}]
        lines, target_class, wemi, _ = retype_entities(
            _SPARTE005, _MT001, None, dctype_vals,
            self._cho_nt, mc_map, ht_map, audio_map, GRAPH_MOCHO,
        )
        types = _rdf_types(lines)
        assert "http://purl.org/ontology/mo/MusicalWork" not in types
        assert "http://purl.org/ontology/mo/MusicalManifestation" in types
        assert "https://w3id.org/ac-ontology/aco#AudioManifestation" not in types
        assert target_class == "http://purl.org/ontology/mo/MusicalManifestation"
        assert wemi == "M"

    @pytest.mark.parametrize("sector", ["sparte001", "sparte002", "sparte005", "sparte006"])
    def test_mt005_video_cho_is_manifestation_only(self, configs, sector):
        """mt005: the ProvidedCHO is ec:MediaResource only, never ec:EditorialWork (D16)."""
        mc_map, ht_map = configs
        audio_map = load_audio_type2class(_CONFIG / "audio_type2class.json")
        lines, target_class, wemi, _ = retype_entities(
            f"http://ddb.vocnet.org/sparte/{sector}", "http://ddb.vocnet.org/medientyp/mt005", None, [],
            self._cho_nt, mc_map, ht_map, audio_map, GRAPH_MOCHO,
        )
        types = _rdf_types(lines)
        assert "http://www.ebu.ch/metadata/ontologies/ebucoreplus#EditorialWork" not in types
        assert "http://www.ebu.ch/metadata/ontologies/ebucoreplus#MediaResource" in types
        assert wemi != "W"

    def test_mt001_group_b_dctype_keeps_aco(self, configs):
        """mt001 + group B dc:type (Hörfunksendung) → aco:AudioManifestation unchanged (B1)."""
        mc_map, ht_map = configs
        _SPARTE005 = "http://ddb.vocnet.org/sparte/sparte005"
        audio_map  = load_audio_type2class(_CONFIG / "audio_type2class.json")
        dctype_vals = [{"$": "Hörfunksendung"}]
        lines, _, _, _ = retype_entities(
            _SPARTE005, _MT001, None, dctype_vals,
            self._cho_nt, mc_map, ht_map, audio_map, GRAPH_MOCHO,
        )
        types = _rdf_types(lines)
        assert "https://w3id.org/ac-ontology/aco#AudioManifestation" in types
        assert "http://purl.org/ontology/mo/MusicalManifestation" not in types

    def test_mt001_sector_specific_entry_matched(self, configs):
        """Sector-specific entry (Magnettonband × sparte004) resolves correctly (B1)."""
        mc_map, ht_map = configs
        _SPARTE004 = "http://ddb.vocnet.org/sparte/sparte004"
        audio_map  = load_audio_type2class(_CONFIG / "audio_type2class.json")
        dctype_vals = [{"$": "Magnettonband"}]
        lines, _, _, _ = retype_entities(
            _SPARTE004, _MT001, None, dctype_vals,
            self._cho_nt, mc_map, ht_map, audio_map, GRAPH_MOCHO,
        )
        types = _rdf_types(lines)
        assert "https://w3id.org/ac-ontology/aco#AudioManifestation" in types
        assert "http://purl.org/ontology/mo/MusicalManifestation" not in types

    def test_multi_htype_dispatch_uses_first(self, configs):
        """Dispatch resolves class from the first htype only; second code is ignored for typing."""
        # htype_007 and htype_020 → rdac:C10007 (DoCO retired, cls-D05)
        # If dispatch used the full string no class would resolve → fallback mocho:Manifestation
        lines, _, _, flags = self._call(_SPARTE001, _MT003, "htype_007 htype_020", configs)
        assert flags["htype_used"] is True
        assert flags["fallback"] is False


class TestLoadAudioType2Class:
    """Loader correctness tests (B1 fix)."""

    def test_non_empty(self):
        """Loader returns a non-empty dict for the real config file."""
        result = load_audio_type2class(_CONFIG / "audio_type2class.json")
        assert len(result) > 0

    def test_sector_agnostic_group_a(self):
        """Sector-agnostic Group A entry keyed as ('', dc_type)."""
        result = load_audio_type2class(_CONFIG / "audio_type2class.json")
        assert result[("", "Schallplatte")] == "A"
        assert result[("", "CD")] == "A"
        assert result[("", "Langspielplatte")] == "A"

    def test_sector_agnostic_group_b(self):
        """Sector-agnostic Group B entry keyed as ('', dc_type)."""
        result = load_audio_type2class(_CONFIG / "audio_type2class.json")
        assert result[("", "Hörfunksendung")] == "B"

    def test_sector_specific_full_iri(self):
        """Sector-specific entry uses full IRI as sector key."""
        result = load_audio_type2class(_CONFIG / "audio_type2class.json")
        key = ("http://ddb.vocnet.org/sparte/sparte004", "Magnettonband")
        assert result[key] == "B"

    def test_skips_doc_and_muster(self):
        """_doc and Muster meta-entries are not loaded as dc:type entries."""
        result = load_audio_type2class(_CONFIG / "audio_type2class.json")
        assert not any(k[1] in {"_doc", "Muster"} for k in result)


# ── emit_creator_triples ──────────────────────────────────────────────────────

class TestEmitCreatorTriples:
    _cho_nt = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "D" * 32 + ">"
    _agent_uri = "http://d-nb.info/gnd/118540238"
    _rdac_c10007 = "http://rdaregistry.info/Elements/c/C10007"
    _rdam_P30329 = "http://rdaregistry.info/Elements/m/P30329"

    def _agents_index(self):
        return {
            self._agent_uri: {
                "about":     self._agent_uri,
                "prefLabel": "Goethe, Johann Wolfgang von",
            }
        }

    def _align(self):
        """Minimal class_prop_align for rdac:C10007/dc:creator → rdam:P30329."""
        dc_creator = "http://purl.org/dc/elements/1.1/creator"
        return {(self._rdac_c10007, dc_creator): self._rdam_P30329}

    def test_track1_iri(self):
        vals = [{"resource": self._agent_uri, "$": "", "lang": ""}]
        lines = emit_creator_triples(
            self._cho_nt, vals, {}, self._rdac_c10007, self._align(), GRAPH_MOCHO,
        )
        preds = _predicates(lines)
        assert rda_object_variant(self._rdam_P30329) in preds   # IRI object (draft 28)

    def test_track2_agent_stub(self):
        vals = [{"resource": self._agent_uri, "$": "Goethe", "lang": ""}]
        lines = emit_creator_triples(
            self._cho_nt, vals, self._agents_index(), self._rdac_c10007,
            self._align(), GRAPH_MOCHO,
        )
        preds = _predicates(lines)
        assert "http://purl.org/dc/terms/creator" in preds
        assert "http://www.w3.org/1999/02/22-rdf-syntax-ns#type" in preds

    def test_label_only_no_track2(self):
        """Label-only creator: Track 2 is silent (no dcterms:creator without URI)."""
        vals = [{"resource": "", "$": "Unbekannt", "lang": "de"}]
        lines = emit_creator_triples(
            self._cho_nt, vals, {}, self._rdac_c10007, self._align(), GRAPH_MOCHO,
        )
        assert "http://purl.org/dc/terms/creator" not in _predicates(lines)
        # cls-D63 / cls-D56 decision 2: a name alone goes to dc:creator, not to the row's object property
        assert _predicates(lines) == {"http://purl.org/dc/elements/1.1/creator"}

    def test_no_match_no_crash(self):
        lines = emit_creator_triples(
            self._cho_nt, [], {}, self._rdac_c10007, {}, GRAPH_MOCHO,
        )
        assert lines == []


# ── emit_contributor_triples ──────────────────────────────────────────────────

class TestEmitContributorTriples:
    _cho_nt   = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "E" * 32 + ">"
    _agent_uri = "http://d-nb.info/gnd/987654321"
    _lido_creation = "http://terminology.lido-schema.org/lido00012"
    _rdac_c10007   = "http://rdaregistry.info/Elements/c/C10007"

    def test_lido_dispatch_matched(self):
        event_idx = {self._agent_uri: {self._lido_creation}}   # a set per participant (draft 35)
        lido_row = {
            "rdam_agent_prop": "http://rdaregistry.info/Elements/m/P30329",
            "dc_agent_fallback": "http://purl.org/dc/elements/1.1/contributor",
        }
        lido_dispatch = {self._lido_creation: lido_row}
        vals = [{"resource": self._agent_uri, "$": "Schiller", "lang": ""}]
        lines = emit_contributor_triples(
            self._cho_nt, vals, event_idx, lido_dispatch,
            self._rdac_c10007, "M", GRAPH_MOCHO,
        )
        preds = _predicates(lines)
        assert "http://rdaregistry.info/Elements/m/object/P30329" in preds   # IRI object (draft 28)

    def test_no_event_fallback_moves_the_agent_iri_to_dcterms_contributor(self):
        """cls-D56 amendment (#57): the fallback for an agent IRI is dcterms:contributor, not dc:contributor."""
        vals = [{"resource": self._agent_uri, "$": "X", "lang": ""}]
        lines = emit_contributor_triples(
            self._cho_nt, vals, {}, {}, self._rdac_c10007, "M", GRAPH_MOCHO,
        )
        preds = _predicates(lines)
        assert "http://purl.org/dc/terms/contributor" in preds
        assert "http://purl.org/dc/elements/1.1/contributor" not in preds

    def test_label_only_literal_fallback(self):
        vals = [{"resource": "", "$": "Anonym", "lang": "de"}]
        lines = emit_contributor_triples(
            self._cho_nt, vals, {}, {}, self._rdac_c10007, "M", GRAPH_MOCHO,
        )
        preds = _predicates(lines)
        assert "http://purl.org/dc/elements/1.1/contributor" in preds
        assert any('"Anonym"@de' in nq for nq in lines)


# ── emit_subject_triples ──────────────────────────────────────────────────────

class TestEmitSubjectTriples:
    _cho_nt = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "F" * 32 + ">"

    def test_iri_subject(self):
        vals = [{"resource": "http://d-nb.info/gnd/4018197-4", "$": "Faust", "lang": "de"}]
        lines = emit_subject_triples(self._cho_nt, vals, {}, GRAPH_MOCHO)
        preds = _predicates(lines)
        assert "http://purl.org/dc/terms/subject" in preds

    def test_literal_subject(self):
        vals = [{"resource": "", "$": "Goethe", "lang": "de"}]
        lines = emit_subject_triples(self._cho_nt, vals, {}, GRAPH_MOCHO)
        preds = _predicates(lines)
        assert "http://purl.org/dc/elements/1.1/subject" in preds

    def test_dedup(self):
        uri = "http://d-nb.info/gnd/4018197-4"
        vals = [
            {"resource": uri, "$": "Faust", "lang": "de"},
            {"resource": uri, "$": "Faust", "lang": "de"},
        ]
        lines = emit_subject_triples(self._cho_nt, vals, {}, GRAPH_MOCHO)
        dcterms_sub_lines = [l for l in lines if "terms/subject" in l]
        assert len(dcterms_sub_lines) == 1


# ── emit_place_stubs ──────────────────────────────────────────────────────────

class TestEmitPlaceStubs:
    def test_emits_label(self):
        places = [{"about": "http://example.org/place/1",
                   "prefLabel": [{"$": "Weimar", "lang": "de"}]}]
        lines = emit_place_stubs(places, GRAPH_MOCHO)
        assert any('"Weimar"@de' in nq for nq in lines)

    def test_no_about_skipped(self):
        places = [{"prefLabel": [{"$": "Weimar", "lang": "de"}]}]
        lines = emit_place_stubs(places, GRAPH_MOCHO)
        assert lines == []

    def test_none_input(self):
        assert emit_place_stubs(None, GRAPH_MOCHO) == []


# ── werk_staging_row ──────────────────────────────────────────────────────────

class TestWerkStagingSectorHtypeHasType:
    """sector, htype and has_type columns for Werk linking."""
    _cho_uri = "https://gemea.ise.fiz-karlsruhe.de/mocho/" + "U" * 32
    _cls = "http://rdaregistry.info/Elements/c/C10007"

    def test_playbill_gets_sector_htype_and_both_has_type_values_in_order(self):
        cho = {"hierarchyType": "htype_026", "title": {"$": "Faust"},
               "hasType": [{"$": "Text"}, {"$": "Theaterzettel"}]}
        row = werk_staging_row(self._cho_uri, cho, self._cls, "http://ddb.vocnet.org/sparte/sparte001")
        assert row is not None
        assert (row["sector"], row["htype"], row["has_type"]) == (1, "htype_026", ["Text", "Theaterzettel"])

    def test_resource_only_has_type_keeps_the_iri_and_missing_values_are_none(self):
        cho = {"hierarchyType": "htype_021", "title": {"$": "Faust"},
               "hasType": {"resource": "http://example.org/type/1"}}
        row = werk_staging_row(self._cho_uri, cho, self._cls)
        assert row is not None
        assert (row["sector"], row["has_type"]) == (None, ["http://example.org/type/1"])

    def test_has_type_label_takes_the_referenced_concept_labels_in_order(self):
        concept = "OBSDFVTOV7SIHIHUDRBXZJ46PWV3LS52"
        cho = {"hierarchyType": "htype_026", "title": {"$": "Faust"},
               "hasType": [{"resource": concept}, {"resource": "http://ddb.vocnet.org/hierarchietyp/ht026"},
                           {"$": "Plakat"}]}
        concepts = [{"about": concept, "prefLabel": [{"$": "Text"}, {"$": "Theaterzettel"}]}]
        row = werk_staging_row(self._cho_uri, cho, self._cls, "http://ddb.vocnet.org/sparte/sparte001", concepts)
        assert row is not None
        assert row["has_type"] == [concept, "http://ddb.vocnet.org/hierarchietyp/ht026", "Plakat"]
        assert row["has_type_label"] == ["Text", "Theaterzettel", "Plakat"]

    def test_no_has_type_gives_an_empty_list(self):
        row = werk_staging_row(self._cho_uri, {"hierarchyType": "htype_021", "title": {"$": "Faust"}}, self._cls,
                               "http://ddb.vocnet.org/sparte/sparte007")
        assert row is not None
        assert (row["sector"], row["has_type"]) == (7, [])


def test_werk_staging_table_gets_the_three_columns(tmp_path):
    """The CLI writes sector, htype and has_type into werk_staging (DuckDB)."""
    import json as _json_ws
    import subprocess
    duckdb = pytest.importorskip("duckdb")
    rec = {"properties": {"item-id": "U" * 32}, "edm": {"RDF": {
        "ProvidedCHO": {"about": "http://www.deutsche-digitale-bibliothek.de/item/" + "U" * 32,
                        "hierarchyType": "htype_021", "title": {"$": "Faust"},
                        "hasType": [{"$": "Text"}, {"$": "Theaterzettel"}]},
        "Concept": [{"about": "http://ddb.vocnet.org/sparte/sparte002"},
                    {"about": "http://ddb.vocnet.org/medientyp/mt003"}]}}}
    jsonl = tmp_path / "in.jsonl"
    jsonl.write_text(_json_ws.dumps(rec) + "\n", encoding="utf-8")
    run = subprocess.run([sys.executable, "-m", "transform", "--jsonl", str(jsonl), "--outdir", str(tmp_path)],
                         cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, check=False)
    assert run.returncode == 0, run.stderr
    con = duckdb.connect(str(tmp_path / "in-werk-staging.duckdb"), read_only=True)
    rows = con.sql("SELECT sector, htype, has_type, has_type_label FROM werk_staging").fetchall()
    con.close()
    assert rows == [(2, "htype_021", ["Text", "Theaterzettel"], ["Text", "Theaterzettel"])]


class TestWerkStagingRow:
    """Staging follows the Werk-linking type groups (werklink-D29)."""
    _cho_uri = "https://gemea.ise.fiz-karlsruhe.de/mocho/" + "G" * 32
    _rdac_c10007 = "http://rdaregistry.info/Elements/c/C10007"

    def _row(self, htype=None, dc_types=(), **extra):
        cho = dict(extra)
        if htype is not None:
            cho["hierarchyType"] = htype
        if dc_types:
            cho["dcType"] = [{"$": t} for t in dc_types]
        return werk_staging_row(self._cho_uri, cho, self._rdac_c10007)

    def test_monograph_is_staged_in_work_group(self):
        row = self._row("htype_021", title={"$": "Faust", "lang": "de"},
                        creator=[{"resource": "http://d-nb.info/gnd/118540238", "$": "Goethe"}])

        assert row is not None
        assert row["type_group"] == "work"
        assert row["gnd_classes"] == ["Work"]
        assert row["dc_title"] == "Faust"
        assert "https://d-nb.info/gnd/118540238" in row["creator_uris"]  # https form (tgdk-D26, #58)
        assert row["target_class"] == self._rdac_c10007

    def test_band_is_staged_like_monograph(self):
        assert self._row("htype_007")["type_group"] == "work"

    def test_multivolume_has_its_own_group(self):
        row = self._row("htype_020")

        assert row["type_group"] == "multivolume"
        assert row["gnd_classes"] == ["Work", "Collection"]

    def test_music_dc_type_stages_without_htype(self):
        assert self._row(None, ["Noten"])["type_group"] == "music"

    def test_not_linked_htype_is_not_staged(self):
        assert self._row("htype_006") is None

    def test_not_linked_htype_wins_over_music_dc_type(self):
        """As in the linker: the not_linked htypes are checked before dc:type."""
        assert self._row("htype_008", ["Noten"]) is None

    def test_no_htype_and_no_typed_dc_type_is_ignored(self):
        assert self._row(None, ["Text"]) is None

    def test_obj_id_extracted(self):
        assert self._row("htype_021")["ddb_obj_id"] == "G" * 32


# ── make_nq ───────────────────────────────────────────────────────────────────

def test_make_nq_format():
    line = make_nq("<http://s>", "<http://p>", '"o"', "https://graph/g")
    assert line == '<http://s> <http://p> "o" <https://graph/g> .'


# ── build_bare_id_index / expand_obj_nt ──────────────────────────────────────

_BARE_CONCEPT = "J" * 32
_BARE_PLACE   = "K" * 32
_BARE_AGENT   = "L" * 32

class TestBuildBareIdIndex:
    def _rdf(self):
        return {
            "Concept": [{"about": _BARE_CONCEPT, "prefLabel": [{"$": "Test", "lang": "de"}]}],
            "Place":   [{"about": _BARE_PLACE,   "prefLabel": [{"$": "Berlin", "lang": "de"}]}],
            "Agent":   [{"about": f"http://d-nb.info/gnd/99999", "prefLabel": "Name"}],
        }

    def test_bare_concept_indexed(self):
        idx = build_bare_id_index(self._rdf())
        assert _BARE_CONCEPT in idx
        assert idx[_BARE_CONCEPT] == f"urn:ddbedm:{_BARE_CONCEPT}"

    def test_bare_place_indexed(self):
        idx = build_bare_id_index(self._rdf())
        assert idx[_BARE_PLACE] == f"urn:ddbedm:{_BARE_PLACE}"

    def test_full_uri_not_indexed(self):
        idx = build_bare_id_index(self._rdf())
        assert "http://d-nb.info/gnd/99999" not in idx

    def test_empty_rdf(self):
        assert build_bare_id_index({}) == {}


class TestExpandObjNt:
    _idx = {_BARE_CONCEPT: f"urn:ddbedm:{_BARE_CONCEPT}"}

    def test_bare_id_resolved(self):
        result = expand_obj_nt(f"<{_BARE_CONCEPT}>", self._idx)
        assert result == f"<urn:ddbedm:{_BARE_CONCEPT}>"

    def test_full_uri_unchanged(self):
        result = expand_obj_nt("<http://example.org/foo>", self._idx)
        assert result == "<http://example.org/foo>"

    def test_urn_unchanged(self):
        result = expand_obj_nt("<urn:ddbedm:XXXX>", self._idx)
        assert result == "<urn:ddbedm:XXXX>"

    def test_literal_unchanged(self):
        result = expand_obj_nt('"hello"@de', self._idx)
        assert result == '"hello"@de'

    def test_unknown_bare_id_unchanged(self):
        result = expand_obj_nt(f"<{'Z' * 32}>", self._idx)
        assert result == f"<{'Z' * 32}>"


# ── emit_ddbedm_triples: bare-ID expansion in property objects ─────────────────

_DDB_ITEM = "http://www.deutsche-digitale-bibliothek.de/item/"
_BARE_CHO  = "M" * 32
_BARE_CONC = "N" * 32

class TestEmitDdbedmBareIds:
    """Bare IDs in property-object positions must be expanded to match entity subjects."""

    def _rdf(self):
        return {
            "ProvidedCHO": [{
                "about":          _BARE_CHO,
                "dcTermsSubject": {"resource": _BARE_CONC},
            }],
            "Concept": [{"about": _BARE_CONC}],
        }

    def test_subject_object_expanded(self):
        lines, _, _, _ = emit_ddbedm_triples(self._rdf(), "https://test/graph")
        subj_line = next(
            (l for l in lines if "terms/subject" in l), None
        )
        assert subj_line is not None, "dcterms:subject triple not emitted"
        assert f"urn:ddbedm:{_BARE_CONC}" in subj_line, (
            f"bare ID not expanded; got: {subj_line}"
        )

    def test_cho_subject_expanded(self):
        lines, _, _, _ = emit_ddbedm_triples(self._rdf(), "https://test/graph")
        cho_uri = _DDB_ITEM + _BARE_CHO
        assert any(cho_uri in l for l in lines), "CHO subject URI not expanded"

    def test_no_bare_id_iri_in_output(self):
        lines, _, _, _ = emit_ddbedm_triples(self._rdf(), "https://test/graph")
        for line in lines:
            parts = line.split()
            for part in parts:
                if part.startswith("<") and part.endswith(">"):
                    inner = part[1:-1]
                    assert inner.startswith(("http", "urn")), (
                        f"bare IRI in output: {part}\n  line: {line}"
                    )


# ── emit_subject_triples: bare-ID expansion ───────────────────────────────────

class TestEmitSubjectTriplesBareId:
    _cho_nt = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "P" * 32 + ">"
    _bare   = "Q" * 32

    def test_bare_id_expanded_via_index(self):
        index = build_mocho_id_index({"Concept": {"about": self._bare}})
        vals = [{"resource": self._bare, "$": "", "lang": ""}]
        lines = emit_subject_triples(self._cho_nt, vals, {}, GRAPH_MOCHO, index)
        assert any(f"<https://gemea.ise.fiz-karlsruhe.de/mocho/concept/{self._bare}>" in l for l in lines)

    def test_bare_id_fallback_concept_mint(self):
        """No index entry (dangling) → concept/<id> by slot class, counted unindexed (draft 18)."""
        ctr: Counter[str] = Counter()
        vals = [{"resource": self._bare, "$": "", "lang": ""}]
        lines = emit_subject_triples(self._cho_nt, vals, {}, GRAPH_MOCHO, None, ctr)
        assert any(f"<https://gemea.ise.fiz-karlsruhe.de/mocho/concept/{self._bare}>" in l for l in lines)
        assert ctr["unindexed"] == 1

    def test_full_uri_unchanged(self):
        uri = "http://d-nb.info/gnd/4018197-4"
        vals = [{"resource": uri, "$": "", "lang": ""}]
        lines = emit_subject_triples(self._cho_nt, vals, {}, GRAPH_MOCHO)
        assert any(uri in l for l in lines)

    def test_label_stub_uses_expanded_uri(self):
        concept = {"about": self._bare, "prefLabel": [{"$": "Faust", "lang": "de"}]}
        index = build_mocho_id_index({"Concept": concept})
        vals = [{"resource": self._bare, "$": "", "lang": ""}]
        lines = emit_subject_triples(
            self._cho_nt, vals, {self._bare: concept}, GRAPH_MOCHO, index
        )
        label_line = next((l for l in lines if '"Faust"@de' in l), None)
        assert label_line is not None
        assert label_line.startswith(f"<https://gemea.ise.fiz-karlsruhe.de/mocho/concept/{self._bare}>")


# ── _MOCHO_SKIP: hasMet excluded from mocho graph ────────────────────────────

def test_hasmet_in_mocho_skip():
    assert "hasMet" in _MOCHO_SKIP, "hasMet must be in _MOCHO_SKIP to prevent edm:hasMet on gemea CHOs"


# ── emit_hastype_triples ──────────────────────────────────────────────────────

_BARE_HT = "R" * 32

class TestEmitHastypeTriples:
    _cho_nt = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "S" * 32 + ">"

    def test_full_uri_emitted(self):
        uri = "http://ddb.vocnet.org/medientyp/mt003"
        vals = [{"resource": uri, "$": "", "lang": ""}]
        lines = emit_hastype_triples(self._cho_nt, vals, {}, GRAPH_MOCHO)
        assert any(EDM_HAS_TYPE in l and uri in l for l in lines)

    def test_bare_id_expanded_via_index(self):
        index = build_mocho_id_index({"Concept": {"about": _BARE_HT}})
        vals = [{"resource": _BARE_HT}]
        lines = emit_hastype_triples(self._cho_nt, vals, {}, GRAPH_MOCHO, index)
        assert any(f"<https://gemea.ise.fiz-karlsruhe.de/mocho/concept/{_BARE_HT}>" in l for l in lines)

    def test_bare_id_fallback_concept_mint(self):
        vals = [{"resource": _BARE_HT}]
        lines = emit_hastype_triples(self._cho_nt, vals, {}, GRAPH_MOCHO)
        assert any(f"<https://gemea.ise.fiz-karlsruhe.de/mocho/concept/{_BARE_HT}>" in l for l in lines)

    def test_label_stub_from_concept(self):
        uri = "http://ddb.vocnet.org/thema/th001"
        concept = {"about": uri, "prefLabel": [{"$": "Musik", "lang": "de"}]}
        vals = [{"resource": uri}]
        lines = emit_hastype_triples(self._cho_nt, vals, {uri: concept}, GRAPH_MOCHO)
        label_line = next((l for l in lines if '"Musik"@de' in l), None)
        assert label_line is not None
        assert uri in label_line

    def test_literal_only_skipped(self):
        vals = [{"resource": "", "$": "Foto", "lang": "de"}]
        lines = emit_hastype_triples(self._cho_nt, vals, {}, GRAPH_MOCHO)
        assert lines == []

    def test_dedup(self):
        uri = "http://ddb.vocnet.org/medientyp/mt003"
        vals = [{"resource": uri}, {"resource": uri}]
        lines = emit_hastype_triples(self._cho_nt, vals, {}, GRAPH_MOCHO)
        assert len([l for l in lines if EDM_HAS_TYPE in l]) == 1


def test_hastype_in_mocho_skip():
    assert "hasType" in _MOCHO_SKIP


def test_currentlocation_in_mocho_skip():
    assert "currentLocation" in _MOCHO_SKIP


# ── _escape_literal — <br> normalization ─────────────────────────────────────

class TestEscapeLiteralBr:
    def test_br_lowercase(self):
        assert _escape_literal("a<br>b") == r"a\nb"

    def test_br_uppercase(self):
        assert _escape_literal("A<BR>B") == r"A\nB"

    def test_br_self_closing(self):
        assert _escape_literal("a<br/>b") == r"a\nb"

    def test_br_xhtml(self):
        assert _escape_literal("a<br />b") == r"a\nb"

    def test_br_mixed_with_other_escapes(self):
        result = _escape_literal('say "hi"<br/>next')
        assert r'\n' in result
        assert r'\"' in result
        assert "<br" not in result


# ── resource_uris ─────────────────────────────────────────────────────────────

class TestResourceUris:
    def test_empty_returns_empty(self):
        assert resource_uris("") == []

    def test_single_full_uri(self):
        uri = "http://d-nb.info/gnd/118540238"
        assert resource_uris(uri) == [uri]

    def test_two_space_separated(self):
        raw = "http://d-nb.info/gnd/123 https://www.geonames.org/456"
        result = resource_uris(raw)
        assert len(result) == 2
        assert "http://d-nb.info/gnd/123" in result
        assert "https://www.geonames.org/456" in result

    def test_bare_id_index_lookup(self):
        bare = "A" * 32
        index = {bare: f"urn:ddbedm:{bare}"}
        result = resource_uris(bare, index, "Concept")
        assert result == [f"urn:ddbedm:{bare}"]

    def test_bare_id_fallback_mint(self):
        bare = "B" * 32
        result = resource_uris(bare, {}, "Concept")
        assert result == [f"urn:ddbedm:{bare}"]

    def test_entity_class_forwarded(self):
        bare = "C" * 32
        result = resource_uris(bare, {}, "Place")
        assert result == [f"urn:ddbedm:{bare}"]

    def test_unsafe_chars_sanitized(self):
        uri = "http://example.org/item<foo>"
        result = resource_uris(uri)
        assert len(result) == 1
        assert "%3C" in result[0] and "%3E" in result[0]


# ── emit_subject_triples — multi-URI ─────────────────────────────────────────

class TestEmitSubjectTriplesMultiUri:
    _cho = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "S" * 32 + ">"
    _g   = GRAPH_MOCHO

    def test_two_uris_produce_two_triples(self):
        uri1 = "http://d-nb.info/gnd/111"
        uri2 = "http://d-nb.info/gnd/222"
        vals = [{"resource": f"{uri1} {uri2}", "$": "", "lang": ""}]
        lines = emit_subject_triples(self._cho, vals, {}, self._g)
        subject_lines = [l for l in lines if "dcterms/terms/subject" in l or "subject" in l]
        assert len([l for l in lines if uri1 in l and "subject" in l]) == 1
        assert len([l for l in lines if uri2 in l and "subject" in l]) == 1

    def test_no_space_in_any_iri(self):
        raw = "http://d-nb.info/gnd/111 http://d-nb.info/gnd/222"
        vals = [{"resource": raw}]
        lines = emit_subject_triples(self._cho, vals, {}, self._g)
        for line in lines:
            parts = line.split()
            for part in parts:
                if part.startswith("<") and part.endswith(">"):
                    assert " " not in part[1:-1]


# ── emit_hastype_triples — multi-URI ─────────────────────────────────────────

class TestEmitHastypeTriplesMultiUri:
    _cho = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "T" * 32 + ">"

    def test_two_uris_produce_two_hastype_triples(self):
        uri1 = "http://ddb.vocnet.org/medientyp/mt001"
        uri2 = "http://ddb.vocnet.org/medientyp/mt003"
        vals = [{"resource": f"{uri1} {uri2}"}]
        lines = emit_hastype_triples(self._cho, vals, {}, GRAPH_MOCHO)
        hastype_lines = [l for l in lines if EDM_HAS_TYPE in l]
        assert len(hastype_lines) == 2


# ── emit_creator_triples — multi-URI + bare ID + agent_uri sanitize ───────────

_CREATOR_CHO = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "X" * 32 + ">"
_CREATOR_G   = GRAPH_MOCHO


class TestEmitCreatorTriplesMultiUri:
    def test_two_uris_produce_two_track1_triples(self):
        uri1 = "http://d-nb.info/gnd/111"
        uri2 = "http://d-nb.info/gnd/222"
        align = {("http://www.w3.org/2002/07/owl#Thing",
                  "http://purl.org/dc/elements/1.1/creator"): "http://example.org/prop"}
        vals = [{"resource": f"{uri1} {uri2}", "$": "", "lang": ""}]
        lines = emit_creator_triples(_CREATOR_CHO, vals, {}, "http://www.w3.org/2002/07/owl#Thing",
                                     align, _CREATOR_G)
        prop_lines = [l for l in lines if "example.org/prop" in l]
        assert len(prop_lines) == 2


class TestEmitCreatorTriplesBareId:
    _bare = "D" * 32

    def test_bare_id_expanded_via_param(self):
        index = build_mocho_id_index({"Agent": {"about": self._bare}})
        align = {("http://www.w3.org/2002/07/owl#Thing",
                  "http://purl.org/dc/elements/1.1/creator"): "http://example.org/prop"}
        vals = [{"resource": self._bare}]
        lines = emit_creator_triples(_CREATOR_CHO, vals, {}, "http://www.w3.org/2002/07/owl#Thing",
                                     align, _CREATOR_G, index)
        assert any(f"<https://gemea.ise.fiz-karlsruhe.de/mocho/agent/{self._bare}>" in l for l in lines)

    def test_agent_uri_sanitized(self):
        unsafe_uri = "http://d-nb.info/gnd/118 540238"  # space in URI
        agent = {"about": unsafe_uri, "prefLabel": "Goethe"}
        agents_index = {unsafe_uri: agent}
        vals = [{"resource": "", "$": "Goethe", "lang": "de"}]
        lines = emit_creator_triples(_CREATOR_CHO, vals, agents_index,
                                     "http://www.w3.org/2002/07/owl#Thing", {}, _CREATOR_G)
        for line in lines:
            for part in line.split():
                if part.startswith("<") and part.endswith(">"):
                    assert " " not in part[1:-1]


# ── emit_contributor_triples — multi-URI + bare ID ────────────────────────────

_CONTRIB_CHO = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "Y" * 32 + ">"


class TestEmitContributorTriplesMultiUri:
    def test_two_uris_produce_two_cho_triples(self):
        uri1 = "http://d-nb.info/gnd/333"
        uri2 = "http://d-nb.info/gnd/444"
        vals = [{"resource": f"{uri1} {uri2}", "$": "", "lang": ""}]
        lines = emit_contributor_triples(_CONTRIB_CHO, vals, {}, {}, "", "M", GRAPH_MOCHO)
        cho_lines = [l for l in lines if _CONTRIB_CHO in l]
        assert len(cho_lines) == 2


class TestEmitContributorTriplesBareId:
    _bare = "E" * 32

    def test_bare_id_expanded_via_param(self):
        index = build_mocho_id_index({"Agent": {"about": self._bare}})
        vals = [{"resource": self._bare}]
        lines = emit_contributor_triples(_CONTRIB_CHO, vals, {}, {}, "", "M", GRAPH_MOCHO, index)
        assert any(f"<https://gemea.ise.fiz-karlsruhe.de/mocho/agent/{self._bare}>" in l for l in lines)


# ── emit_creator_triples — prefLabel list (Bug 1 fix) ────────────────────────

_CREATOR_AGENT_URI = "http://d-nb.info/gnd/118540238"


class TestEmitCreatorTriplesPrefLabel:
    """Track 2 rdfs:label must come from agent.prefLabel list (not isinstance(str) check)."""

    _cho = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "C" * 32 + ">"
    _g   = GRAPH_MOCHO

    def _agent(self, pref):
        return {"about": _CREATOR_AGENT_URI, "prefLabel": pref}

    def test_preflabel_list_dict_emitted(self):
        agent = self._agent([{"$": "Goethe, Johann Wolfgang von", "lang": "de"}])
        vals  = [{"resource": _CREATOR_AGENT_URI, "$": "Goethe", "lang": "de"}]   # resolved before emission (draft 34)
        lines = emit_creator_triples(self._cho, vals, {_CREATOR_AGENT_URI: agent}, "", {}, self._g)
        assert any("Goethe, Johann Wolfgang von" in l for l in lines)

    def test_preflabel_lang_tagged(self):
        agent = self._agent([{"$": "Schiller, Friedrich", "lang": "de"}])
        vals  = [{"resource": _CREATOR_AGENT_URI, "$": "Schiller", "lang": "de"}]
        lines = emit_creator_triples(self._cho, vals, {_CREATOR_AGENT_URI: agent}, "", {}, self._g)
        assert any('"Schiller, Friedrich"@de' in l for l in lines)

    def test_preflabel_empty_list_falls_back_to_label(self):
        agent = self._agent([])
        vals  = [{"resource": _CREATOR_AGENT_URI, "$": "Fallback", "lang": "de"}]
        lines = emit_creator_triples(self._cho, vals, {_CREATOR_AGENT_URI: agent}, "", {}, self._g)
        assert any('"Fallback"' in l for l in lines)

    def test_uri_track2_uses_agents_index_preflabel(self):
        agent = self._agent([{"$": "Goethe, Johann Wolfgang von", "lang": "de"}])
        vals  = [{"resource": _CREATOR_AGENT_URI, "$": "", "lang": ""}]
        lines = emit_creator_triples(
            self._cho, vals, {_CREATOR_AGENT_URI: agent}, "", {}, self._g,
        )
        assert any("Goethe, Johann Wolfgang von" in l for l in lines)


# ── emit_contributor_triples — agents_index label (Bug 2 fix) ────────────────

_CONTRIB_AGENT_URI = "http://d-nb.info/gnd/118607626"


class TestEmitContributorTriplesAgentLabel:
    """agents_index prefLabel used for URI case; literal-match emits agent stub."""

    _cho = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "Z" * 32 + ">"
    _g   = GRAPH_MOCHO

    def _agent(self, pref=None):
        return {
            "about": _CONTRIB_AGENT_URI,
            "prefLabel": pref or [{"$": "Schiller, Friedrich", "lang": "de"}],
        }

    def test_uri_case_uses_agents_index_preflabel(self):
        agent = self._agent()
        vals  = [{"resource": _CONTRIB_AGENT_URI, "$": "Schiller", "lang": "de"}]
        lines = emit_contributor_triples(
            self._cho, vals, {}, {}, "", "M", self._g,
            agents_index={_CONTRIB_AGENT_URI: agent},
        )
        label_lines = [l for l in lines if "label" in l.lower()]
        assert any("Schiller, Friedrich" in l for l in label_lines), \
            "Expected agents_index prefLabel, not val['$'] literal"

    def test_uri_case_fallback_to_literal_label_when_no_index(self):
        vals  = [{"resource": _CONTRIB_AGENT_URI, "$": "Schiller", "lang": "de"}]
        lines = emit_contributor_triples(self._cho, vals, {}, {}, "", "M", self._g)
        label_lines = [l for l in lines if "label" in l.lower()]
        assert any('"Schiller"' in l for l in label_lines)

    def test_literal_match_emits_agent_stub(self):
        # draft 34: the name is matched before emission and arrives with the Agent's resource
        agent = self._agent()
        vals  = [{"resource": _CONTRIB_AGENT_URI, "$": "Schiller, Friedrich", "lang": "de"}]
        lines = emit_contributor_triples(
            self._cho, vals, {}, {}, "", "M", self._g,
            agents_index={_CONTRIB_AGENT_URI: agent},
        )
        assert any(_CONTRIB_AGENT_URI in l for l in lines), "Expected agent.about URI"
        assert any("label" in l.lower() for l in lines)

    def test_name_without_resource_stays_literal_even_if_the_index_had_it(self):
        agent = self._agent()
        vals  = [{"resource": "", "$": "Schiller, Friedrich", "lang": "de"}]
        lines = emit_contributor_triples(
            self._cho, vals, {}, {}, "", "M", self._g,
            agents_index={"Schiller, Friedrich": agent},
        )
        assert not any(_CONTRIB_AGENT_URI in l for l in lines)
        assert any('"Schiller, Friedrich"@de' in l for l in lines)

    def test_literal_no_match_emits_plain_literal(self):
        vals  = [{"resource": "", "$": "Unknown Person", "lang": "de"}]
        lines = emit_contributor_triples(self._cho, vals, {}, {}, "", "M", self._g)
        assert any('"Unknown Person"@de' in l for l in lines)
        assert not any("d-nb.info" in l for l in lines)


# ── emit_prov_triples — provider_isil sanitize ────────────────────────────────

class TestEmitProvTriplesIsil:
    """Decision 27 (gemea #34, amended 2026-12-15): provider ISIL as wdt:P791 "<code>" + owl:sameAs <ZDB IRI>, in both writers."""

    ZDB = "http://ld.zdb-services.de/resource/organisations/"
    WDT_ISIL = "<http://www.wikidata.org/prop/direct/P791>"
    SAME_AS = "<http://www.w3.org/2002/07/owl#sameAs>"

    @staticmethod
    def _emit(isil: str, counters: Counter[str] | None = None) -> list[str]:
        from transform.emitters import emit_prov_triples
        record = {
            "properties": {"item-id": "A" * 32},
            "provider-info": {"provider-ddb-id": "org123", "provider-isil": isil},
            "source": {},
        }
        return emit_prov_triples(record, f"http://example.org/{'A' * 32}", GRAPH_PROV, counters=counters, tokens=TOKENS)

    def _isil_lines(self, lines: list[str]) -> list[str]:
        return [l for l in lines if self.WDT_ISIL in l or self.SAME_AS in l or "isil>" in l]

    def test_zdb_iri_gives_code_literal_and_same_as(self):
        lines = self._isil_lines(self._emit(self.ZDB + "DE-2396"))
        assert any(f'{self.WDT_ISIL} "DE-2396"' in l for l in lines)
        assert any(f"{self.SAME_AS} <{self.ZDB}DE-2396>" in l for l in lines)
        assert len(lines) == 2
        assert not any("mocho#isil" in l for l in lines)

    @pytest.mark.parametrize("code", ["DE-2396-1", "DE-MUS-062122", "DE-101e"])
    def test_code_with_suffix_kept_as_given(self, code):
        lines = self._isil_lines(self._emit(self.ZDB + code))
        assert any(f'{self.WDT_ISIL} "{code}"' in l for l in lines)

    def test_https_zdb_base_accepted(self):
        iri = self.ZDB.replace("http://", "https://") + "DE-2396"
        lines = self._isil_lines(self._emit(iri))
        assert any(f'{self.WDT_ISIL} "DE-2396"' in l for l in lines)
        assert any(f"{self.SAME_AS} <{iri}>" in l for l in lines)

    @pytest.mark.parametrize("value, counted", [
        ("DE-2396", 1), ("http://example.org/x", 1), (ZDB + "DE-1/extra", 1), (ZDB, 1), ("", 0),
    ])
    def test_other_values_give_no_isil_line_and_are_counted(self, value, counted):
        counters: Counter[str] = Counter()
        lines = self._isil_lines(self._emit(value, counters))
        assert lines == []
        assert counters["provider_isil_unparsed"] == counted

    def test_regenerate_prov_nq_writes_the_same_two_lines(self, tmp_path):
        duckdb = pytest.importorskip("duckdb")
        from transform.prescan import regenerate_prov_nq
        prov_db = tmp_path / "prov.duckdb"
        from transform.prescan import init_prov_db
        init_prov_db(prov_db)
        conn = duckdb.connect(str(prov_db))
        conn.execute("INSERT INTO prov_entities (uri, entity_type, isil) VALUES (?, 'prov_provider', ?)",
                     ["urn:ddbedm:provider:org123", self.ZDB + "DE-2396"])
        conn.execute("INSERT INTO prov_entities (uri, entity_type) VALUES ('urn:gemea:prov:graph-level', 'prov_graph')")
        conn.close()
        out = tmp_path / "prov-shared.nq"
        regenerate_prov_nq(prov_db, out)
        shared = sorted(self._isil_lines(out.read_text(encoding="utf-8").splitlines()))
        emitted = sorted(self._isil_lines(self._emit(self.ZDB + "DE-2396")))
        assert shared == emitted
        assert len(shared) == 2

    def test_no_writer_emits_mocho_isil_or_dbpedia(self, tmp_path):
        for value in (self.ZDB + "DE-2396", "DE-2396", "DE-<isil>"):
            lines = self._emit(value)
            assert not any("mocho#isil" in l for l in lines)
            assert not any("dbpedia.org" in l for l in lines)


# ── emit_place_stubs — split about ───────────────────────────────────────────

class TestEmitPlaceStubsSplitAbout:
    def test_space_separated_about_uses_first_only(self):
        uri1 = "http://d-nb.info/gnd/4044283-4"
        uri2 = "https://www.geonames.org/2855745"
        places = [{"about": f"{uri1} {uri2}", "prefLabel": [{"$": "Potsdam", "lang": "de"}]}]
        lines = emit_place_stubs(places, GRAPH_MOCHO)
        subjects = {l.split()[0] for l in lines}
        assert subjects == {f"<{uri1}>"}
        assert not any(uri2 in l.split()[0] for l in lines)

    def test_no_space_in_subject_iri(self):
        places = [{"about": "http://a.org/1 http://b.org/2",
                   "prefLabel": [{"$": "X", "lang": "de"}]}]
        lines = emit_place_stubs(places, GRAPH_MOCHO)
        for line in lines:
            subj = line.split()[0]
            assert " " not in subj[1:-1]


# ── emit_aggregation_triples — split resource URIs ───────────────────────────

class TestEmitAggregationSplitUri:
    _cho = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "Z" * 32 + ">"

    def test_isshownat_two_uris(self):
        agg = {"isShownAt": {"resource": "http://a.org/1 http://b.org/2"}}
        lines = emit_aggregation_triples(agg, self._cho, GRAPH_MOCHO)
        src_lines = [l for l in lines if "source" in l or "DCTERMS" in l or
                     "http://purl.org/dc/terms/source" in l]
        assert len(lines) == 2

    def test_no_space_in_any_iri(self):
        agg = {
            "isShownAt":   {"resource": "http://a.org/1 http://a.org/2"},
            "object":      [{"resource": "http://b.org/1 http://b.org/2"}],
        }
        lines = emit_aggregation_triples(agg, self._cho, GRAPH_MOCHO)
        for line in lines:
            for part in line.split():
                if part.startswith("<") and part.endswith(">"):
                    assert " " not in part[1:-1]


# ── emit_current_location_triples ─────────────────────────────────────────────

_EDM_CURRENT_LOC = EDM_NS + "currentLocation"
_CURLOC_CHO = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "L" * 32 + ">"
_P40162 = "http://rdaregistry.info/Elements/i/datatype/P40162"   # rdai:P40162 "has location of item" (datatype)
_CURLOC_TOKEN = "#/currentLocation/"
_CURLOC_ITEM = "http://www.deutsche-digitale-bibliothek.de/item/" + "L" * 32


def _curloc_rdf(val: dict | list, **nodes) -> dict:
    """A ProvidedCHO with one currentLocation value and extra entity nodes (Place=..., TimeSpan=...)."""
    return {"ProvidedCHO": {"about": _CURLOC_ITEM, "currentLocation": val}, **nodes}


def _curloc_ddbedm(val: dict | list, **nodes) -> list[str]:
    """Objects of the ProvidedCHO's edm:currentLocation lines in graph/ddbedm."""
    lines, _, _, _ = emit_ddbedm_triples(_curloc_rdf(val, **nodes), GRAPH_DDBEDM)
    return [line.split(" ", 2)[2].rsplit(" <", 1)[0] for line in lines
            if line.startswith(f"<{_CURLOC_ITEM}> <{_EDM_CURRENT_LOC}> ")]


def _curloc_mocho(val: dict | list, **nodes) -> tuple[list[str], Counter]:
    """graph/mocho lines of emit_current_location_triples with the record's index, and the counters."""
    rdf = _curloc_rdf(val, **nodes)
    ctr: Counter = Counter()
    lines = emit_current_location_triples(_CURLOC_CHO, val, {}, GRAPH_MOCHO, build_mocho_id_index(rdf), ctr)
    return lines, ctr


class TestEmitCurrentLocationTriples:
    def test_single_uri_emitted(self):
        uri = "http://d-nb.info/gnd/4044283-4"
        vals = [{"resource": uri, "$": "", "lang": ""}]
        lines = emit_current_location_triples(_CURLOC_CHO, vals, {}, GRAPH_MOCHO)
        assert any(_EDM_CURRENT_LOC in l and uri in l for l in lines)

    def test_current_location_text_on_p40162(self):
        # draft 29 test 8 (cls-D73): text-only value on rdai:P40162 "has location of item" (datatype variant)
        vals = [{"resource": "", "$": "Stadtbibliothek", "lang": "de"}]
        ctr: Counter = Counter()
        lines = emit_current_location_triples(_CURLOC_CHO, vals, {}, GRAPH_MOCHO, ctr=ctr)
        assert lines == [f'{_CURLOC_CHO} <{_P40162}> "Stadtbibliothek"@de <{GRAPH_MOCHO}> .']
        assert ctr["current_location_text"] == 1
        ddbedm = _curloc_ddbedm({"resource": "", "$": "Stadtbibliothek", "lang": "de"})
        assert [obj for obj in ddbedm] == ['"Stadtbibliothek"@de']

    def test_two_uris_produce_two_triples(self):
        uri1 = "http://d-nb.info/gnd/4044283-4"
        uri2 = "https://www.geonames.org/2855745"
        vals = [{"resource": f"{uri1} {uri2}"}]
        lines = emit_current_location_triples(_CURLOC_CHO, vals, {}, GRAPH_MOCHO)
        assert len([l for l in lines if _EDM_CURRENT_LOC in l]) == 2

    def test_label_stub_from_place(self):
        uri = "http://d-nb.info/gnd/4044283-4"
        place = {"about": uri, "prefLabel": [{"$": "Potsdam", "lang": "de"}]}
        vals = [{"resource": uri}]
        lines = emit_current_location_triples(_CURLOC_CHO, vals, {uri: place}, GRAPH_MOCHO)
        assert any('"Potsdam"@de' in l and uri in l for l in lines)

    def test_no_rdf_type_emitted(self):
        uri = "http://d-nb.info/gnd/4044283-4"
        place = {"about": uri, "prefLabel": [{"$": "X", "lang": "de"}]}
        vals = [{"resource": uri}]
        lines = emit_current_location_triples(_CURLOC_CHO, vals, {uri: place}, GRAPH_MOCHO)
        rdf_type = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
        assert not any(rdf_type in l for l in lines)

    def test_dedup(self):
        uri = "http://d-nb.info/gnd/4044283-4"
        vals = [{"resource": uri}, {"resource": uri}]
        lines = emit_current_location_triples(_CURLOC_CHO, vals, {}, GRAPH_MOCHO)
        assert len([l for l in lines if _EDM_CURRENT_LOC in l]) == 1

    def test_bare_id_expanded(self):
        bare = "F" * 32
        index = build_mocho_id_index({"Place": {"about": bare}})
        vals = [{"resource": bare}]
        lines = emit_current_location_triples(_CURLOC_CHO, vals, {}, GRAPH_MOCHO, index)
        assert any(f"<https://gemea.ise.fiz-karlsruhe.de/mocho/place/{bare}>" in l for l in lines)


class TestCurrentLocationDangling:
    """Sprint-01 draft 29 `dangling currentLocation`."""

    def test_1_hash_token_dropped_in_mocho(self):
        lines, ctr = _curloc_mocho({"resource": _CURLOC_TOKEN})
        assert lines == []
        assert ctr["current_location_dangling"] == 1 and ctr["unindexed"] == 0

    def test_2_hash_token_dropped_in_ddbedm(self):
        lines, _, _, _ = emit_ddbedm_triples(_curloc_rdf({"resource": _CURLOC_TOKEN}), GRAPH_DDBEDM)
        assert not any(f"<{_EDM_CURRENT_LOC}>" in line for line in lines)
        assert not any(" <#" in line for line in lines)

    def test_3_unknown_bare_id_dropped_in_both(self):
        val = {"resource": "U" * 32}
        lines, ctr = _curloc_mocho(val)
        assert lines == [] and ctr["current_location_dangling"] == 1
        assert _curloc_ddbedm(val) == []

    def test_4_bare_id_with_node_kept(self):
        bare = "F" * 32
        lines, ctr = _curloc_mocho({"resource": bare}, Place={"about": bare})
        assert any(f"<https://gemea.ise.fiz-karlsruhe.de/mocho/place/{bare}>" in line for line in lines)
        assert ctr["current_location_dangling"] == 0
        assert _curloc_ddbedm({"resource": bare}, Place={"about": bare}) == [f"<urn:ddbedm:{bare}>"]

    def test_5_mixed_parts_keep_the_gnd_only(self):
        gnd = "http://d-nb.info/gnd/4044283-4"
        val = {"resource": f"{_CURLOC_TOKEN} {gnd}"}
        lines, ctr = _curloc_mocho(val)
        assert [line.split()[2] for line in lines] == [f"<{gnd}>"]
        assert ctr["current_location_dangling"] == 1
        assert _curloc_ddbedm(val) == [f"<{gnd}>"]

    def test_6_no_iri_class_unchanged(self):
        ts = "T" * 32
        lines, ctr = _curloc_mocho({"resource": ts}, TimeSpan={"about": ts})
        assert lines == [] and ctr["dropped_other"] == 1 and ctr["current_location_dangling"] == 0
        assert _curloc_ddbedm({"resource": ts}, TimeSpan={"about": ts}) == [f"<urn:ddbedm:{ts}>"]

    def test_7_dangling_with_text_goes_to_p40162(self):
        lines, ctr = _curloc_mocho({"resource": _CURLOC_TOKEN, "$": "Berlin", "lang": "de"})
        assert lines == [f'{_CURLOC_CHO} <{_P40162}> "Berlin"@de <{GRAPH_MOCHO}> .']
        assert ctr["current_location_dangling"] == 1 and ctr["current_location_text"] == 1

    def test_9_shared_node_gone(self):
        for _ in range(2):
            lines, _ = _curloc_mocho({"resource": _CURLOC_TOKEN})
            assert not any("place/#/currentLocation/" in line for line in lines)

    def test_10_other_hash_tokens_unchanged(self):
        rdf = {"ProvidedCHO": {"about": _CURLOC_ITEM, "dcTermsSubject": {"resource": "#/subject/-1"}},
               "Place": {"about": "#/currentLocation/country", "prefLabel": {"$": "Deutschland"}}}
        lines, _, _, _ = emit_ddbedm_triples(rdf, GRAPH_DDBEDM)
        assert any("<#/subject/-1>" in line for line in lines)
        assert any(line.startswith("<urn:ddbedm:#/currentLocation/country> ") for line in lines)

    def test_11_hash_token_with_text_keeps_the_text_in_ddbedm(self):
        # draft 42 (597df73) is the branch base: the $ text stays next to the dropped IRI
        assert _curloc_ddbedm({"resource": _CURLOC_TOKEN, "$": "Berlin"}) == ['"Berlin"']

    def test_12_token_and_bare_id_with_node(self):
        bare = "F" * 32
        val = {"resource": f"{_CURLOC_TOKEN} {bare}"}
        lines, ctr = _curloc_mocho(val, Place={"about": bare, "prefLabel": {"$": "Cottbus"}})
        place = f"<https://gemea.ise.fiz-karlsruhe.de/mocho/place/{bare}>"
        assert lines == [f"{_CURLOC_CHO} <{_EDM_CURRENT_LOC}> {place} <{GRAPH_MOCHO}> ."]
        assert ctr["current_location_dangling"] == 1
        assert _curloc_ddbedm(val, Place={"about": bare}) == [f"<urn:ddbedm:{bare}>"]

    def test_13_mocho_iri_keys_in_stats(self):
        mc, ht, at, cpa, lido = _fixture_configs()
        rec = {"edm": {"RDF": {"ProvidedCHO": {"about": _CURLOC_ITEM},
                               "Concept": [{"about": "http://ddb.vocnet.org/medientyp/mt002"},
                                           {"about": "http://ddb.vocnet.org/sparte/sparte007"}]}}}
        _, _, _, pred = transform_record(rec, None, mc, ht, at, cpa, lido)
        assert pred["mocho_iri"]["current_location_dangling"] == 0
        assert pred["mocho_iri"]["current_location_text"] == 0

    @pytest.mark.parametrize("obj_id", ["223ZWIZMKRPEKXZ567L5J3NCOK7QHZQF", "QRNTRQOLCNGXXKKAFJK4CDK6UOHCKA64",
                                        "2226TW4ETCTDQ4VIJMLZJTLWINBLNMAX"])
    def test_14_saved_records_lose_the_token_line(self, obj_id):
        lines = _run_fixture(f"curloc_{obj_id}")
        assert not any(f"<{_EDM_CURRENT_LOC}>" in line for line in lines if f"/{obj_id}>" in line.split()[0])
        assert not any(_CURLOC_TOKEN + ">" in line for line in lines)

    def test_14_control_record_unchanged(self):
        obj_id = "222RIUG3SOQP2H6NE623CU477HKE6CLT"
        mc, ht, at, cpa, lido = _fixture_configs()
        with open(_FIXTURES / f"curloc_{obj_id}.json", encoding="utf-8") as f:
            streams, *_ = transform_record(_json.load(f), None, mc, ht, at, cpa, lido)
        lines = [nq for g in ("ddbedm", "mocho") for nq in streams.get(g, [])]
        golden = (_FIXTURES / f"curloc_{obj_id}_597df73.nq").read_text(encoding="utf-8").splitlines()
        assert lines == golden

    def test_15_both_graphs_drop_the_same_parts(self):
        bare, ts, gnd = "F" * 32, "T" * 32, "http://d-nb.info/gnd/4044283-4"
        cases = [({"resource": _CURLOC_TOKEN}, {}), ({"resource": "U" * 32}, {}),
                 ({"resource": f"{_CURLOC_TOKEN} {gnd}"}, {}), ({"resource": ts}, {"TimeSpan": {"about": ts}}),
                 ({"resource": f"{_CURLOC_TOKEN} {bare}"}, {"Place": {"about": bare}})]
        for val, nodes in cases:
            parts = val["resource"].split()
            _, ctr = _curloc_mocho(val, **nodes)
            assert len(parts) - len(_curloc_ddbedm(val, **nodes)) == ctr["current_location_dangling"]

    def test_16_pred_ctr(self):
        _, _, pred, _ = emit_ddbedm_triples(_curloc_rdf({"resource": _CURLOC_TOKEN}), GRAPH_DDBEDM)
        assert pred["edm:currentLocation"] == 0
        val = {"resource": f"{_CURLOC_TOKEN} http://d-nb.info/gnd/4044283-4"}
        _, _, pred, _ = emit_ddbedm_triples(_curloc_rdf(val), GRAPH_DDBEDM)
        assert pred["edm:currentLocation"] == 1


# ── TestFixtures — integration tests on real corpus records ───────────────────

_FIXTURES = Path(__file__).parent / "fixtures"
_CONFIG   = CONFIG_DIR


def _fixture_configs():
    from transform.loaders import (
        load_audio_type2class,
        load_class_prop_alignment,
        load_htype_map,
        load_lido_event_types,
        load_mediatype_class,
    )
    return (
        load_mediatype_class(_CONFIG / "lookup_mediatype_class.csv"),
        load_htype_map(_CONFIG / "lookup_htype_doco_rico.csv"),
        load_audio_type2class(_CONFIG / "audio_type2class.json"),
        load_class_prop_alignment(_CONFIG / "lookup_class_prop_alignment.csv"),
        load_lido_event_types(_CONFIG / "lido_event_types.csv"),
    )


import json as _json


def _run_fixture(name: str) -> list[str]:
    mc_map, ht_map, at_map, cpa, lido = _fixture_configs()
    with open(_FIXTURES / f"{name}.json", encoding="utf-8") as f:
        rec = _json.load(f)
    streams, *_ = transform_record(rec, None, mc_map, ht_map, at_map, cpa, lido)
    return [nq for lines in (streams or {}).values() for nq in lines]


class TestMochoNamespace:
    """Sprint-01 draft 19 (gemea #43): one MOCHO namespace, https://w3id.org/mocho#, in every pipeline."""

    def test_namespace_value(self):
        assert MOCHO_NS == "https://w3id.org/mocho#"

    def test_werk_linking_uses_the_transform_constant(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "werk-linking"))
        import nquads
        assert nquads.MOCHO == MOCHO_NS

    @pytest.mark.parametrize("name", ["multi_uri", "br_tag", "bare_id"])
    def test_fixture_output_has_no_old_namespace(self, name):
        lines = _run_fixture(name)
        assert lines
        # the v1 namespace lived under …/ddbkg/; nothing in the output may point there any more
        assert not any("ise-fizkarlsruhe.github.io/ddbkg/" in l for l in lines)

    def test_fixture_output_uses_the_new_namespace(self):
        lines = [l for name in ("multi_uri", "br_tag", "bare_id") for l in _run_fixture(name)]
        assert any(MOCHO_NS in l for l in lines)


class TestFixtures:
    def test_multi_uri_no_space_in_iri(self):
        lines = _run_fixture("multi_uri")
        for line in lines:
            for part in line.split():
                if part.startswith("<") and part.endswith(">"):
                    assert " " not in part[1:-1], f"Space in IRI: {part}"

    def test_multi_uri_place_split(self):
        lines = _run_fixture("multi_uri")
        gnd_uri  = "http://d-nb.info/gnd/4044283-4"
        geo_uri  = "https://www.geonames.org/2855745"
        place_subjects = {l.split()[0] for l in lines if "prefLabel" in l or "label" in l.lower()}
        assert any(gnd_uri in l for l in lines), "GND place URI missing"
        assert not any(f"{gnd_uri} {geo_uri}" in l for l in lines), "URIs not split"

    def test_br_tag_normalized(self):
        lines = _run_fixture("br_tag")
        assert not any("<br" in l.lower() for l in lines), "<br> tag not normalized"
        assert any(r"\n" in l for l in lines), r"Expected \n in output"

    def test_bare_id_hastype_expanded(self):
        bare = "DJVX2BT7X2HN24O6YRDOQM6T3CNZYYY6"
        lines = _run_fixture("bare_id")
        assert not any(f"<{bare}>" in l for l in lines), "Bare ID not expanded"
        assert any(f"urn:ddbedm:{bare}" in l for l in lines), "Expanded URN missing"


# ── mocho:mediaType and mocho:sector as vocnet IRIs ───────────────────────────

_MT002 = "http://ddb.vocnet.org/medientyp/mt002"
_SPARTE006 = "http://ddb.vocnet.org/sparte/sparte006"
_MOCHO_MEDIATYPE = MOCHO_NS + "mediaType"
_MOCHO_SECTOR    = MOCHO_NS + "sector"
_CHO_ID = "A" * 32


class TestLibraryCreatorClsD63:
    """cls-D63 (#57): the library row writes mocho:hasCreator to a typed, labelled agent; names go to dc:creator."""

    GND = "http://d-nb.info/gnd/118540238"
    HAS_CREATOR = MOCHO_NS + "hasCreator"
    DC_CREATOR = "http://purl.org/dc/elements/1.1/creator"
    DCT_CREATOR = "http://purl.org/dc/terms/creator"
    P30329 = "http://rdaregistry.info/Elements/m/P30329"   # rdam:P30329 "has creator agent of manifestation"
    TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
    OBJECT_PROPS = (MOCHO_NS + "hasCreator", "http://purl.org/dc/terms/creator",
                    "https://www.ica.org/standards/RiC/ontology#hasCreator")

    def _mocho(self, cho_extra: dict, agents: list[dict] | None = None, htype: str = "htype_021") -> list[str]:
        rdf: dict = {"ProvidedCHO": {"about": f"http://www.deutsche-digitale-bibliothek.de/item/{_CHO_ID}",
                                     "hierarchyType": htype, **cho_extra},
                     "Concept": [{"about": "http://ddb.vocnet.org/medientyp/mt003"},
                                 {"about": "http://ddb.vocnet.org/sparte/sparte002"}]}
        if agents:
            rdf["Agent"] = agents
        mc_map, ht_map, at_map, cpa, lido = _fixture_configs()
        rec = {"properties": {"item-id": _CHO_ID}, "edm": {"RDF": rdf}}
        return transform_record(rec, None, mc_map, ht_map, at_map, cpa, lido)[0]["mocho"]

    def _count(self, lines: list[str], s: str, p: str) -> int:
        return sum(1 for l in lines if l.startswith(s + " ") and f" {p} " in l)

    def test_gnd_creator_with_agent_node(self):
        lines = self._mocho({"creator": [{"resource": self.GND, "$": "Goethe"}]},
                            [{"about": self.GND, "prefLabel": [{"$": "Goethe, Johann Wolfgang von"}]}])
        agent = f"<{canonical_gnd(self.GND)}>"
        assert any(f"<{self.HAS_CREATOR}> {agent}" in l for l in lines)
        assert any(f"<{self.DCT_CREATOR}> {agent}" in l for l in lines)
        assert self._count(lines, agent, self.TYPE) == 1
        assert any(l.startswith(agent) and "Goethe, Johann Wolfgang von" in l for l in lines)
        assert not any("/P30329>" in l for l in lines)

    def test_creator_iri_without_agent_node_is_typed_and_labelled(self):
        lines = self._mocho({"creator": [{"resource": self.GND, "$": "Goethe"}]})
        agent = f"<{canonical_gnd(self.GND)}>"
        assert any(f"<{self.HAS_CREATOR}> {agent}" in l for l in lines)
        assert self._count(lines, agent, self.TYPE) == 1
        assert any(l.startswith(agent) and '"Goethe"' in l for l in lines)

    def test_name_only_creator_is_dc_creator(self):
        lines = self._mocho({"creator": [{"$": "Unbekannt", "lang": "de"}]})
        assert any(f"<{self.DC_CREATOR}> \"Unbekannt\"@de" in l for l in lines)
        assert not any(f"<{self.HAS_CREATOR}> \"" in l for l in lines)

    @pytest.mark.parametrize("name", ["multi_uri", "br_tag", "bare_id"])
    def test_fixtures_have_no_p30329_and_no_literal_on_object_properties(self, name):
        mc_map, ht_map, at_map, cpa, lido = _fixture_configs()
        with open(_FIXTURES / f"{name}.json", encoding="utf-8") as f:
            rec = _json.load(f)
        mocho = transform_record(rec, None, mc_map, ht_map, at_map, cpa, lido)[0]["mocho"]
        assert not any("/P30329>" in l for l in mocho)
        for line in mocho:
            _, p, rest = line.split(" ", 2)
            if p.strip("<>") in self.OBJECT_PROPS:
                assert rest.startswith("<"), line


class TestGndHttps:
    """Sprint-01 draft 49 (#58, tgdk-D26): every GND entity IRI in graph/mocho is https; graph/ddbedm keeps DDB's form."""

    ID = "100000231"
    HTTP = "http://d-nb.info/gnd/"
    HTTPS = "https://d-nb.info/gnd/"
    DCT_C = "http://purl.org/dc/terms/contributor"

    def _record(self, obj: str, cho_extra: dict, agents: list[dict] | None = None) -> dict:
        rdf: dict = {"ProvidedCHO": {"about": f"http://www.deutsche-digitale-bibliothek.de/item/{obj}", **cho_extra},
                     "Concept": [{"about": "http://ddb.vocnet.org/medientyp/mt003"},
                                 {"about": "http://ddb.vocnet.org/sparte/sparte002"}]}
        if agents:
            rdf["Agent"] = agents
        return {"properties": {"item-id": obj}, "edm": {"RDF": rdf}}

    def _run(self, record: dict):
        mc_map, ht_map, at_map, cpa, lido = _fixture_configs()
        return transform_record(record, None, mc_map, ht_map, at_map, cpa, lido)

    def _gnd_terms(self, lines: list[str], scheme: str) -> set[str]:
        return {t for l in lines for t in l.split(" ")[:3:2] if t.startswith("<" + scheme)}

    def test_one_id_in_two_records_gives_one_iri(self):
        a = self._record("A" * 32, {"contributor": [{"resource": self.HTTP + self.ID}]},
                         [{"about": self.HTTP + self.ID, "prefLabel": [{"$": "X"}]}])
        b = self._record("B" * 32, {"contributor": [{"resource": self.HTTPS + self.ID}]},
                         [{"about": self.HTTPS + self.ID, "prefLabel": [{"$": "X"}]}])
        ma, mb = self._run(a)[0]["mocho"], self._run(b)[0]["mocho"]
        assert self._gnd_terms(ma, self.HTTPS) == self._gnd_terms(mb, self.HTTPS) == {f"<{self.HTTPS}{self.ID}>"}
        assert not self._gnd_terms(ma + mb, self.HTTP)

    def test_both_forms_in_one_record_one_iri_and_duplicates_dropped(self):
        rec = self._record("C" * 32, {"contributor": [{"resource": self.HTTP + self.ID},
                                                       {"resource": self.HTTPS + self.ID}]})
        streams, _, dispatch, _ = self._run(rec)
        links = [l for l in streams["mocho"] if f" <{self.DCT_C}> " in l]
        assert links == [l for l in links if f"<{self.HTTPS}{self.ID}>" in l]
        assert len(links) == 1
        # draft 35 rule 3: the contributor emitter writes one line per IRI (compared as canonical_gnd), so the
        # http copy never reaches the end-of-record pass
        assert dispatch["gnd_scheme_duplicate_dropped"] == 0
        assert dispatch["gnd_scheme_rewritten"] >= 1

    def test_graph_ddbedm_keeps_the_delivered_scheme(self):
        rec = self._record("D" * 32, {"contributor": [{"resource": self.HTTP + self.ID}]})
        streams, *_ = self._run(rec)
        assert self._gnd_terms(streams["ddbedm"], self.HTTP)
        assert not self._gnd_terms(streams["ddbedm"], self.HTTPS)

    def test_subject_place_and_publisher_links_are_https(self):
        rec = self._record("E" * 32, {"dcTermsSubject": [{"resource": self.HTTP + "4018197-4"}],
                                     "spatial": [{"resource": self.HTTP + "4066009-6"}],
                                     "dcPublisher": [{"resource": self.HTTP + "2008311-7"}]})
        mocho = self._run(rec)[0]["mocho"]
        assert not self._gnd_terms(mocho, self.HTTP)
        assert {f"<{self.HTTPS}4018197-4>", f"<{self.HTTPS}4066009-6>", f"<{self.HTTPS}2008311-7>"} <= \
            self._gnd_terms(mocho, self.HTTPS)

    def test_literal_with_a_gnd_url_is_unchanged(self):
        rec = self._record("F" * 32, {"description": [{"$": "siehe http://d-nb.info/gnd/123"}]})
        mocho = self._run(rec)[0]["mocho"]
        assert any('"siehe http://d-nb.info/gnd/123"' in l for l in mocho)

    def test_canonical_gnd(self):
        from transform.utils import canonical_gnd
        assert canonical_gnd(self.HTTP + "118540238") == self.HTTPS + "118540238"
        assert canonical_gnd(self.HTTPS + "118540238") == self.HTTPS + "118540238"
        assert canonical_gnd("https://d-nb.info/standards/elementset/gnd#Work") == \
            "https://d-nb.info/standards/elementset/gnd#Work"
        org = "http://www.deutsche-digitale-bibliothek.de/organization/X"
        assert canonical_gnd(org) == org

    @pytest.mark.parametrize("line, n", [
        ("<http://d-nb.info/gnd/1> <urn:p> <urn:o> <urn:g> .", 1),
        ("<urn:s> <urn:p> <http://d-nb.info/gnd/1> <urn:g> .", 1),
        ("<http://d-nb.info/gnd/1> <urn:p> <http://d-nb.info/gnd/2> <urn:g> .", 2),
        ("<urn:s> <urn:p> <urn:o> <urn:g> .", 0),
        ('<urn:s> <urn:p> "http://d-nb.info/gnd/1" <urn:g> .', 0),
    ])
    def test_canonical_gnd_line(self, line, n):
        from transform.utils import canonical_gnd_line
        new, count = canonical_gnd_line(line)
        assert count == n
        assert "<http://d-nb.info/gnd/" not in new
        assert new.endswith("<urn:g> .")

    def test_resolve_agent_across_schemes(self):
        from transform.utils import resolve_agent
        agent = {"about": self.HTTPS + self.ID}
        assert resolve_agent(self.HTTP + self.ID, {self.HTTPS + self.ID: agent}) is agent

    def test_werk_staging_creator_is_https(self):
        from transform.emitters import werk_staging_row
        row = werk_staging_row("urn:x", {"hierarchyType": "htype_021", "title": {"$": "Faust"},
                                         "creator": [{"resource": self.HTTP + "118540238"}]},
                               "http://rdaregistry.info/Elements/c/C10007")
        assert row is not None
        assert row["creator_uris"] == [self.HTTPS + "118540238"]

    @pytest.mark.parametrize("name", ["multi_uri", "br_tag", "bare_id"])
    def test_fixtures_have_no_http_gnd_iri_in_graph_mocho(self, name):
        mc_map, ht_map, at_map, cpa, lido = _fixture_configs()
        with open(_FIXTURES / f"{name}.json", encoding="utf-8") as f:
            rec = _json.load(f)
        streams, *_ = transform_record(rec, None, mc_map, ht_map, at_map, cpa, lido)
        assert not self._gnd_terms(streams["mocho"], self.HTTP)


class TestDcAgentIrisAndPublishers:
    """Sprint-01 draft 48 (#57; #21 for dcPublisher): DC agent elements carry literals only in graph/mocho."""

    GND = "http://d-nb.info/gnd/118540238"
    PUB = "http://d-nb.info/gnd/2008311-7"
    DC_C = "http://purl.org/dc/elements/1.1/contributor"
    DC_P = "http://purl.org/dc/elements/1.1/publisher"
    DCT_C = "http://purl.org/dc/terms/contributor"
    DCT_P = "http://purl.org/dc/terms/publisher"
    LIDO = "http://terminology.lido-schema.org/"
    P30083 = "http://rdaregistry.info/Elements/m/P30083"   # rdam:P30083 "has publisher agent"

    def _record(self, cho_extra: dict, events: list[dict] | None = None, agents: list[dict] | None = None) -> dict:
        rdf: dict = {"ProvidedCHO": {"about": f"http://www.deutsche-digitale-bibliothek.de/item/{_CHO_ID}",
                                     **cho_extra},
                     "Concept": [{"about": "http://ddb.vocnet.org/medientyp/mt003"},
                                 {"about": "http://ddb.vocnet.org/sparte/sparte002"}]}
        if events:
            rdf["Event"] = events
        if agents:
            rdf["Agent"] = agents
        return {"properties": {"item-id": _CHO_ID}, "edm": {"RDF": rdf}}

    def _run(self, record: dict):
        mc_map, ht_map, at_map, cpa, lido = _fixture_configs()
        return transform_record(record, None, mc_map, ht_map, at_map, cpa, lido)

    @staticmethod
    def _pairs(lines: list[str], pred: str) -> list[str]:
        return [l.split(" ", 2)[2].rsplit(" ", 2)[0] for l in lines if f" <{pred}> " in l]

    def test_contributor_iri_without_event(self):
        streams, _, dispatch, _ = self._run(self._record({"contributor": [{"resource": self.GND, "$": "Goethe"}]}))
        assert self._pairs(streams["mocho"], self.DCT_C) == [f"<{canonical_gnd(self.GND)}>"]
        assert not any(o.startswith("<") for o in self._pairs(streams["mocho"], self.DC_C))
        assert any(f"<{canonical_gnd(self.GND)}> <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <{MOCHO_NS}Agent>" in l
                   for l in streams["mocho"])
        assert dispatch["dc_agent_iri_rerouted"] == {self.DC_C: 1}

    def test_event_row_with_dc_contributor_cell(self):
        ev = [{"about": "E1", "hasType": {"resource": self.LIDO + "lido00011"},
               "P11_had_participant": [{"resource": self.GND}]}]
        streams, *_ = self._run(self._record({"contributor": [{"resource": self.GND}]}, ev))
        assert self._pairs(streams["mocho"], self.DCT_C) == [f"<{canonical_gnd(self.GND)}>"]

    def test_role_property_is_unchanged(self):
        ev = [{"about": "E1", "hasType": {"resource": self.LIDO + "lido00228"},
               "P11_had_participant": [{"resource": self.GND}]}]
        streams, *_ = self._run(self._record({"contributor": [{"resource": self.GND}]}, ev))
        assert self._pairs(streams["mocho"], rda_object_variant(self.P30083)) == [f"<{canonical_gnd(self.GND)}>"]
        assert self._pairs(streams["mocho"], self.DCT_C) == []

    def test_literal_contributor_stays_dc(self):
        streams, *_ = self._run(self._record({"contributor": [{"$": "Müller, Anna", "lang": ""}]}))
        assert self._pairs(streams["mocho"], self.DC_C) == ['"Müller, Anna"']

    def test_label_only_contributor_resolved_to_a_gnd_agent(self):
        agents = [{"about": self.GND, "prefLabel": [{"$": "Goethe, Johann Wolfgang von"}]}]
        streams, *_ = self._run(self._record({"contributor": [{"$": "Goethe, Johann Wolfgang von"}]},
                                             agents=agents))
        assert self._pairs(streams["mocho"], self.DCT_C) == [f"<{canonical_gnd(self.GND)}>"]

    def test_dcpublisher_link_and_literal(self):
        rec = self._record({"dcPublisher": [{"resource": self.PUB, "$": "Cotta"}, {"$": "Teubner"}]})
        streams, _, dispatch, _ = self._run(rec)
        assert self._pairs(streams["mocho"], self.DCT_P) == [f"<{canonical_gnd(self.PUB)}>"]
        assert '"Teubner"' in self._pairs(streams["mocho"], self.DC_P)
        assert not any(o.startswith("<") for o in self._pairs(streams["mocho"], self.DC_P))
        assert f"<{self.PUB}>" in self._pairs(streams["ddbedm"], self.DC_P)  # graph/ddbedm keeps http
        assert dispatch["dc_agent_iri_rerouted"] == {self.DC_P: 1}

    def test_iri_predicate(self):
        from transform.emitters import iri_predicate
        counter: Counter[str] = Counter()
        assert iri_predicate(self.DC_C, counter) == self.DCT_C
        assert iri_predicate(self.DC_P, counter) == self.DCT_P
        assert iri_predicate("http://purl.org/dc/elements/1.1/creator", counter) == "http://purl.org/dc/terms/creator"
        assert iri_predicate(self.P30083, counter) == self.P30083
        assert sum(counter.values()) == 3

    @pytest.mark.parametrize("name", ["multi_uri", "br_tag", "bare_id"])
    def test_fixtures_have_no_dc_agent_iri_in_graph_mocho(self, name):
        mc_map, ht_map, at_map, cpa, lido = _fixture_configs()
        with open(_FIXTURES / f"{name}.json", encoding="utf-8") as f:
            rec = _json.load(f)
        streams, *_ = transform_record(rec, None, mc_map, ht_map, at_map, cpa, lido)
        for line in streams["mocho"]:
            _, p, rest = line.split(" ", 2)
            if p.strip("<>") in (self.DC_C, self.DC_P, "http://purl.org/dc/elements/1.1/creator"):
                assert not rest.startswith("<"), line


class TestRetiredClassesMt007AndMediaTypes:
    """Sprint-01 draft 21 (gemea #44): retired classes out, sector 7 rows, mt007 typed, media-type precedence."""

    MANI = MOCHO_NS + "Manifestation"
    C10007 = "http://rdaregistry.info/Elements/c/C10007"   # rdac:C10007 "Manifestation"
    AUDIO = "https://w3id.org/ac-ontology/aco#AudioManifestation"
    S = "http://ddb.vocnet.org/sparte/sparte00"
    M = "http://ddb.vocnet.org/medientyp/mt0"
    RETIRED = ("ImmovableWork", "ImageManifestation", "ImageWork")

    def _types(self, sector: str, mediatype: str, htype: str | None = None) -> set[str]:
        mc_map, ht_map, at_map, cpa, lido = _fixture_configs()
        cho: dict = {"about": f"http://example.org/{_CHO_ID}"}
        if htype:
            cho["hierarchyType"] = htype
        lines, *_ = emit_mocho_triples(
            {"ProvidedCHO": cho}, f"https://gemea.ise.fiz-karlsruhe.de/mocho/{_CHO_ID}",
            f"http://www.deutsche-digitale-bibliothek.de/item/{_CHO_ID}", sector, mediatype,
            mc_map, ht_map, at_map, cpa, lido, GRAPH_MOCHO,
        )
        return _rdf_types(lines)

    def _record(self, concepts: list[str], htype: str | None = None) -> dict:
        cho: dict = {"about": f"http://www.deutsche-digitale-bibliothek.de/item/{_CHO_ID}"}
        if htype:
            cho["hierarchyType"] = htype
        return {"properties": {"item-id": _CHO_ID},
                "edm": {"RDF": {"ProvidedCHO": cho, "Concept": [{"about": c} for c in concepts]}}}

    def _transform(self, concepts: list[str], htype: str | None = None):
        mc_map, ht_map, at_map, cpa, lido = _fixture_configs()
        return transform_record(self._record(concepts, htype), None, mc_map, ht_map, at_map, cpa, lido)

    def test_sector2_image_without_htype_is_manifestation(self):
        assert self._types(self.S + "2", self.M + "02") == {self.MANI}

    @pytest.mark.parametrize("sector, mt, expected", [
        ("3", "01", {"https://w3id.org/ac-ontology/aco#AudioManifestation"}),
        ("3", "02", {"https://w3id.org/mocho#Manifestation"}),
        ("5", "02", {"https://w3id.org/mocho#Manifestation"}),
        ("6", "02", {"https://w3id.org/mocho#Manifestation"}),
    ])
    def test_interim_classes_until_drafts_38_and_40(self, sector, mt, expected):
        assert self._types(self.S + sector, self.M + mt) == expected

    def test_sector1_image_without_archival_htype_falls_back(self):
        assert self._types(self.S + "1", self.M + "02") == {self.MANI}

    def test_sector7_rows_follow_sector4(self):
        assert self._types(self.S + "7", self.M + "01") == {self.AUDIO}
        assert self._types(self.S + "7", self.M + "03") == {self.C10007}
        assert self.C10007 in self._types(self.S + "7", self.M + "03", "htype_018")
        assert self._types(self.S + "7", self.M + "07") == {self.MANI}
        assert self._types(self.S + "7", self.M + "10") == {self.MANI}

    def test_mt007_record_is_typed_in_graph_mocho_without_werk_row(self):
        streams, werk_row, dispatch, _ = self._transform([self.M + "07", self.S + "2"], "htype_018")
        assert self.C10007 in _rdf_types(streams["mocho"])
        assert werk_row is None
        assert dispatch["is_mt007"] is True
        streams, _, _, _ = self._transform([self.M + "07", self.S + "4"])
        assert _rdf_types(streams["mocho"]) == {self.MANI}

    @pytest.mark.parametrize("order", [("02", "03"), ("03", "02")])
    def test_two_media_types_same_class_both_written(self, order):
        streams, _, dispatch, _ = self._transform([self.M + order[0], self.M + order[1], self.S + "2"])
        media = sorted(l.split()[2] for l in streams["mocho"] if f"<{MOCHO_NS}mediaType>" in l)
        assert media == [f"<{self.M}02>", f"<{self.M}03>"]
        assert dispatch["mediatype"] == self.M + "03"
        assert dispatch["multi_mediatype"] is True
        assert _rdf_types(streams["mocho"]) == {self.C10007}

    def test_no_media_type_htype_decides_and_no_media_type_triple(self):
        streams, _, _, _ = self._transform([self.S + "2"], "htype_018")
        assert self.C10007 in _rdf_types(streams["mocho"])
        assert not any(f"<{MOCHO_NS}mediaType>" in l for l in streams["mocho"])
        streams, _, _, _ = self._transform([self.S + "2"])
        assert _rdf_types(streams["mocho"]) == {self.MANI}

    def test_dispatch_mediatype_precedence(self):
        from transform.utils import dispatch_mediatype
        assert dispatch_mediatype([self.M + "02", self.M + "03"]) == self.M + "03"
        assert dispatch_mediatype([self.M + "05"]) == self.M + "05"
        assert dispatch_mediatype([]) == "any"

    def test_no_retired_class_in_lookups_constants_tests_or_fixtures(self):
        root = Path(__file__).resolve().parents[3]
        files = [root / "config/transform" / n for n in
                 ("lookup_mediatype_class.csv", "lookup_htype_doco_rico.csv", "lookup_class_prop_alignment.csv")]
        files += [root / "scripts/transform/constants.py"]
        files += sorted((root / "scripts/transform/tests/fixtures").glob("*.nq"))
        for f in files:
            text = f.read_text(encoding="utf-8")
            assert not any(f"mocho#{c}" in text or f"mocho:{c}" in text for c in self.RETIRED), f.name


class TestDocoRetired:
    """Sprint-01 draft 17 (gemea #26): no DoCO class in the htype lookup or the code (cls-D05)."""

    def test_htype_lookup_has_no_doco_class(self):
        from transform.loaders import load_htype_map
        ht_map = load_htype_map(_CONFIG / "lookup_htype_doco_rico.csv")
        iris = [t for types, _ in ht_map.values() for t in types]
        assert iris
        assert not any(t.startswith("http://purl.org/spar/doco/") for t in iris)

    def test_no_doco_in_transform_code_or_config(self):
        root = Path(__file__).resolve().parents[3]
        hits = []
        for folder in ("scripts/transform", "config/transform"):
            for f in (root / folder).rglob("*"):
                if not f.is_file() or f.name in {"test_transform.py", "lookup_htype_doco_rico.json"}:
                    continue
                if f.suffix not in {".py", ".csv", ".json"}:
                    continue
                text = f.read_text(encoding="utf-8", errors="replace")
                if "spar/doco" in text or "doco:" in text:
                    hits.append(str(f.relative_to(root)))
        assert hits == []


class TestVraRetiredAndEventPlaces:
    """Sprint-01 draft 27 (gemea #46): no VRA Core term; LIDO roles and Work-level event places (cls-D02, cls-D57)."""

    GND_AGENT = "http://d-nb.info/gnd/118540238"
    PLACE = "http://d-nb.info/gnd/4066009-6"
    OTHER_PLACE = "http://d-nb.info/gnd/4005728-8"
    LIDO = "http://terminology.lido-schema.org/"
    HAS_CREATOR = MOCHO_NS + "hasCreator"
    P30329 = "http://rdaregistry.info/Elements/m/P30329"   # rdam:P30329 "has creator agent of manifestation"
    P30081 = "http://rdaregistry.info/Elements/m/P30081"   # rdam:P30081 "has producer agent of unpublished manifestation"
    P10218 = "http://rdaregistry.info/Elements/w/P10218"   # rdaw:P10218 "has place of origin of work"
    P10051 = "http://rdaregistry.info/Elements/w/P10051"   # rdaw:P10051 "has designer agent"
    P10287 = "http://rdaregistry.info/Elements/w/P10287"   # rdaw:P10287 "has commissioning agent"
    RDAC_WORK = "http://rdaregistry.info/Elements/c/C10001"  # rdac:C10001 "Work"
    SPATIAL = "http://purl.org/dc/terms/spatial"
    _TEST_SECTOR = "http://example.org/sector/work-level"

    def _run(self, sector: str, mediatype: str, event: str, *, spatial: list[str] | None = None,
             place: str | None = None, work_level: bool = False) -> list[str]:
        mc_map, ht_map, at_map, cpa, lido = _fixture_configs()
        if work_level:
            # No shipped row makes a record Work-level before draft 40; a test-only row does.
            mc_map = {**mc_map, (sector, mediatype): {"use_htype": False, "rdf_type_w": self.RDAC_WORK,
                                                       "rdf_type_m": ""}}
        ev: dict = {"about": "EV1", "hasType": {"resource": self.LIDO + event},
                    "P11_had_participant": [{"resource": self.GND_AGENT}]}
        if place:
            ev["happenedAt"] = [{"resource": place}]
        cho: dict = {"about": f"http://example.org/{_CHO_ID}",
                     "contributor": [{"resource": self.GND_AGENT, "$": "Goethe"}]}
        if spatial:
            cho["spatial"] = [{"resource": s} for s in spatial]
        rdf = {"ProvidedCHO": cho, "Event": [ev]}
        lines, *_ = emit_mocho_triples(
            rdf, f"https://gemea.ise.fiz-karlsruhe.de/mocho/{_CHO_ID}",
            f"http://www.deutsche-digitale-bibliothek.de/item/{_CHO_ID}", sector, mediatype,
            mc_map, ht_map, at_map, cpa, lido, GRAPH_MOCHO,
        )
        return lines

    def _objects_of(self, lines: list[str], pred: str) -> list[str]:
        return [l.split()[2] for l in lines if f"<{pred}>" in l]

    def test_sector6_image_creation_has_no_vra_and_writes_has_creator(self):
        lines = self._run(_SPARTE006, _MT002, "lido00012")
        assert not any("purl.org/vra/" in l for l in lines)
        assert MOCHO_NS + "Manifestation" in _rdf_types(lines)
        assert self._objects_of(lines, self.HAS_CREATOR) == [f"<{canonical_gnd(self.GND_AGENT)}>"]

    @pytest.mark.parametrize("event, pred", [("lido01127", MOCHO_NS + "hasCreator"),
                                             ("lido00007", "http://rdaregistry.info/Elements/m/object/P30081")])
    def test_photography_and_production_on_a_manifestation(self, event, pred):
        lines = self._run(_SPARTE006, _MT002, event)
        assert self._objects_of(lines, pred) == [f"<{canonical_gnd(self.GND_AGENT)}>"]
        assert not any("/P30329>" in l for l in lines)

    def test_work_level_event_place_takes_place_of_origin_once(self):
        lines = self._run(self._TEST_SECTOR, _MT002, "lido00012", spatial=[self.PLACE], place=self.PLACE,
                          work_level=True)
        assert self._objects_of(lines, rda_object_variant(self.P10218)) == [f"<{canonical_gnd(self.PLACE)}>"]
        assert self._objects_of(lines, self.SPATIAL) == []

    def test_work_level_spatial_value_no_event_names_is_written_as_today(self):
        lines = self._run(self._TEST_SECTOR, _MT002, "lido00012", spatial=[self.PLACE, self.OTHER_PLACE],
                          place=self.PLACE, work_level=True)
        assert self._objects_of(lines, rda_object_variant(self.P10218)) == [f"<{canonical_gnd(self.PLACE)}>"]
        assert self._objects_of(lines, self.SPATIAL) == [f"<{canonical_gnd(self.OTHER_PLACE)}>"]

    def test_manifestation_level_event_place_keeps_spatial(self):
        lines = self._run(_SPARTE006, _MT002, "lido00012", spatial=[self.PLACE], place=self.PLACE)
        assert self._objects_of(lines, self.SPATIAL) == [f"<{canonical_gnd(self.PLACE)}>"]
        assert self._objects_of(lines, self.P10218) == []

    @pytest.mark.parametrize("event, pred", [("lido00224", "http://rdaregistry.info/Elements/w/object/P10051"),
                                             ("lido00226", "http://rdaregistry.info/Elements/w/object/P10287")])
    def test_work_level_designing_and_commissioning(self, event, pred):
        lines = self._run(self._TEST_SECTOR, _MT002, event, work_level=True)
        assert self._objects_of(lines, pred) == [f"<{canonical_gnd(self.GND_AGENT)}>"]

    def test_commissioning_place_cell_dc_spatial_keeps_spatial(self):
        lines = self._run(self._TEST_SECTOR, _MT002, "lido00226", spatial=[self.PLACE], place=self.PLACE,
                          work_level=True)
        assert self._objects_of(lines, self.SPATIAL) == [f"<{canonical_gnd(self.PLACE)}>"]

    def test_loader_has_no_vra_columns_and_reads_the_work_place(self):
        from transform.loaders import load_lido_event_types
        rows = load_lido_event_types(_CONFIG / "lido_event_types.csv")
        creation = rows[self.LIDO + "lido00012"]
        assert not any(k.startswith("vra") for k in creation)
        assert creation["rdaw_place_prop"] == self.P10218
        assert creation["rdam_agent_prop"] == self.HAS_CREATOR

    def test_mocho_work_selects_the_rdaw_agent_column(self):
        row = {"rdaw_agent_prop": "http://rdaregistry.info/Elements/w/P10065",
               "dc_agent_fallback": "http://purl.org/dc/elements/1.1/contributor"}
        lines = emit_contributor_triples(
            "<urn:x>", [{"resource": self.GND_AGENT, "$": "X"}], {self.GND_AGENT: {self.LIDO + "lido00012"}},
            {self.LIDO + "lido00012": row}, MOCHO_NS + "Work", "W", GRAPH_MOCHO,
        )
        assert "http://rdaregistry.info/Elements/w/object/P10065" in _predicates(lines)   # IRI object (draft 28)

    def test_verify_tool_flags_vra(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
        vto = pytest.importorskip("verify_transform_output")   # the tool is not distributed; the test skips where it is absent
        assert vto.check_no_vra(["<urn:a> <urn:p> <urn:o> ."])[0]
        assert not vto.check_no_vra(["<urn:a> <http://purl.org/vra/title> \"x\" ."])[0]

    def test_no_vra_in_code_config_or_queries(self):
        root = Path(__file__).resolve().parents[3]
        skip = {"verify_transform_output.py", "test_transform.py"}
        hits = []
        for folder in ("scripts/transform", "config/transform", "queries"):
            for f in (root / folder).rglob("*"):
                if not f.is_file() or f.name in skip or f.suffix not in {".py", ".csv", ".json", ".rq", ".sh"}:
                    continue
                for n, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if line.lstrip().startswith("#"):
                        continue  # comments that record the retirement stay
                    if "purl.org/vra" in line or "vra:" in line:
                        hits.append(f"{f.relative_to(root)}:{n}")
        assert hits == []


class TestEmitMochoMediaTypeSector:

    @staticmethod
    def _run(sector: str, mediatype: str, cho_fields: dict | None = None) -> list[str]:
        mc_map, ht_map, at_map, cpa, lido = _fixture_configs()
        rdf = {"ProvidedCHO": {"about": f"http://example.org/{_CHO_ID}", **(cho_fields or {})}}
        cho_uri = f"https://gemea.ise.fiz-karlsruhe.de/mocho/{_CHO_ID}"
        ddb_uri = f"http://www.deutsche-digitale-bibliothek.de/item/{_CHO_ID}"
        lines, *_ = emit_mocho_triples(
            rdf, cho_uri, ddb_uri, sector, mediatype,
            mc_map, ht_map, at_map, cpa, lido, GRAPH_MOCHO,
        )
        return lines

    def test_mediatype_iri_emitted(self):
        lines = self._run(_SPARTE006, _MT002)
        assert any(f"<{_MOCHO_MEDIATYPE}>" in l and f"<{_MT002}>" in l for l in lines)

    def test_mediatype_any_not_emitted(self):
        lines = self._run("any", "any")
        assert not any(f"<{_MOCHO_MEDIATYPE}>" in l for l in lines)

    def test_mediatype_no_literal(self):
        lines = self._run(_SPARTE006, _MT002, cho_fields={"edmType": "IMAGE"})
        assert not any(f"<{_MOCHO_MEDIATYPE}>" in l and '"IMAGE"' in l for l in lines)

    def test_sector_iri_emitted(self):
        lines = self._run(_SPARTE006, _MT002)
        assert any(f"<{_MOCHO_SECTOR}>" in l and f"<{_SPARTE006}>" in l for l in lines)

    def test_sector_any_not_emitted(self):
        lines = self._run("any", _MT002)
        assert not any(f"<{_MOCHO_SECTOR}>" in l for l in lines)


# ── Archival records: RiC-O alignment and containment (tgdk-D11, #17) ─────────

_RICO = "https://www.ica.org/standards/RiC/ontology#"
_DC_TITLE = "http://purl.org/dc/elements/1.1/title"
_DC_IDENTIFIER = "http://purl.org/dc/elements/1.1/identifier"
_DCT_IS_PART_OF = "http://purl.org/dc/terms/isPartOf"
_RICO_INCLUDED = _RICO + "isDirectlyIncludedIn"
_ARCH_ID   = "B" * 32
_PARENT_ID = "P" * 32
_PARENT_URI = f"http://www.deutsche-digitale-bibliothek.de/item/{_PARENT_ID}"


def _run_archival(cho_fields: dict, things: list[dict] | None = None,
                  sector: str = _SPARTE001, mediatype: str = _MT003) -> tuple[list[str], dict]:
    mc_map, ht_map, at_map, cpa, lido = _fixture_configs()
    rdf: dict = {"ProvidedCHO": {"about": f"http://www.deutsche-digitale-bibliothek.de/item/{_ARCH_ID}",
                                 **cho_fields}}
    if things is not None:
        rdf["PhysicalThing"] = things
    lines, _, _, flags = emit_mocho_triples(
        rdf, f"https://gemea.ise.fiz-karlsruhe.de/mocho/{_ARCH_ID}",
        f"http://www.deutsche-digitale-bibliothek.de/item/{_ARCH_ID}", sector, mediatype,
        mc_map, ht_map, at_map, cpa, lido, GRAPH_MOCHO,
    )
    return lines, flags


def _links(lines: list[str]) -> list[tuple[str, str]]:
    """(predicate, object) of every containment triple."""
    result = []
    for line in lines:
        parts = line.split()
        if parts[1] in (f"<{_DCT_IS_PART_OF}>", f"<{_RICO_INCLUDED}>"):
            result.append((parts[1].strip("<>"), parts[2].strip("<>")))
    return result


class TestArchivalRecordResourceAlignment:

    def test_archivale_gets_rico_title_date_and_identifier(self):
        lines, _ = _run_archival({
            "hierarchyType": "htype_034",
            "title": [{"$": "Brief an Goethe"}],
            "date": [{"$": "1808"}],
            "identifier": [{"$": "Rep. 1 Nr. 2"}],
        })
        preds = _predicates(lines)
        assert _RICO + "RecordResource" in _rdf_types(lines)
        assert _DC_TITLE in preds and _DC_IDENTIFIER in preds   # draft 32: dc:title / dc:identifier (#35)
        assert _RICO + "hasOrHadTitle" not in preds and _RICO + "hasOrHadIdentifier" not in preds
        assert _RICO + "creationDate" in preds

    def test_rico_alignment_rows_target_dc(self) -> None:
        """Draft 32: the eight RiC-O rows write dc:title / dc:identifier; no row targets the object properties."""
        _mc, _ht, _at, cpa, _lido = _fixture_configs()  # type: ignore[no-untyped-call]
        for cls in ("RecordSet", "Record", "RecordResource", "RecordPart"):
            assert cpa[(_RICO + cls, _DC_TITLE)] == _DC_TITLE
            assert cpa[(_RICO + cls, _DC_IDENTIFIER)] == _DC_IDENTIFIER
        assert not {_RICO + "hasOrHadTitle", _RICO + "hasOrHadIdentifier"} & set(cpa.values())

    def test_rico_title_written_once(self) -> None:
        lines, _ = _run_archival({"hierarchyType": "htype_038", "title": [{"$": "Brief", "lang": "de"}]})
        assert _RICO + "Record" in _rdf_types(lines)
        titles = [l for l in lines if l.split(" ", 2)[1] == f"<{_DC_TITLE}>"]
        assert len(titles) == 1 and '"Brief"@de' in titles[0]

    def test_rico_identifier_kinds(self) -> None:
        lines, _ = _run_archival({"hierarchyType": "htype_034", "identifier": [
            {"$": "https://example.org/id/2"}, {"resource": "https://example.org/id/1"}]})
        objects = sorted(l.split(" ", 2)[2].rsplit(" <", 1)[0] for l in lines
                         if l.split(" ", 2)[1] == f"<{_DC_IDENTIFIER}>")
        # draft 32 §G: an IRI identifier is an xsd:anyURI literal (dc:identifier is a datatype property, cls-D76)
        assert objects == ['"https://example.org/id/1"^^<http://www.w3.org/2001/XMLSchema#anyURI>',
                           '"https://example.org/id/2"']

    def test_rico_language_unchanged(self) -> None:
        lines, _ = _run_archival({"hierarchyType": "htype_034",
                                  "dcTermsLanguage": [{"resource": f"{_ISO639_2}ger", "lang": None, "$": ""}]})
        assert any(l.startswith(f"<https://gemea.ise.fiz-karlsruhe.de/mocho/{_ARCH_ID}> <{_RICO}hasOrHadLanguage> "
                                f"<{_ISO639_2}ger> ") for l in lines)

    def test_archivale_name_only_creator_is_dc_creator(self):
        """A name alone never sits on rico:hasCreator (an object property; cls-D56 decision 2, cls-D63)."""
        lines, _ = _run_archival({
            "hierarchyType": "htype_034",
            "creator": [{"$": "Schiller, Friedrich"}],
        })
        assert any("<http://purl.org/dc/elements/1.1/creator>" in l and '"Schiller, Friedrich"' in l for l in lines)
        assert not any(f"<{_RICO}hasCreator>" in l for l in lines)

    def test_archivale_iri_creator_keeps_rico_has_creator(self):
        lines, _ = _run_archival({
            "hierarchyType": "htype_034",
            "creator": [{"resource": "http://d-nb.info/gnd/118607626", "$": "Schiller, Friedrich"}],
        })
        assert any(f"<{_RICO}hasCreator>" in l and "<https://d-nb.info/gnd/118607626>" in l for l in lines)


class TestArchivalContainment:

    def test_archival_child_of_archival_parent_uses_is_directly_included_in(self):
        lines, flags = _run_archival(
            {"hierarchyType": "htype_034", "isPartOf": [{"resource": _PARENT_URI}]},
            [{"about": _PARENT_URI, "hierarchyType": "htype_031"}],
        )
        assert _links(lines) == [(_RICO_INCLUDED, _PARENT_URI)]
        assert flags["archival_link_rico"] == 1
        assert flags["archival_link_unresolved"] == 0

    def test_bare_32_char_parent_id_resolves_against_physical_thing(self):
        lines, _ = _run_archival(
            {"hierarchyType": "htype_032", "isPartOf": [{"resource": _PARENT_ID}]},
            [{"about": _PARENT_ID, "hierarchyType": "htype_030"}],
        )
        # draft 18: the written parent is the PhysicalThing's mocho IRI, the RiC-O choice is unchanged
        assert _links(lines) == [(_RICO_INCLUDED, f"https://gemea.ise.fiz-karlsruhe.de/mocho/physicalthing/{_PARENT_ID}")]

    def test_physical_thing_htype_as_literal_dict_is_read(self):
        lines, _ = _run_archival(
            {"hierarchyType": "htype_034", "isPartOf": [{"resource": _PARENT_URI}]},
            [{"about": _PARENT_URI, "hierarchyType": {"$": "htype_032"}}],
        )
        assert _links(lines) == [(_RICO_INCLUDED, _PARENT_URI)]

    def test_parent_outside_record_keeps_dcterms_is_part_of_and_counts_unresolved(self):
        lines, flags = _run_archival(
            {"hierarchyType": "htype_035", "isPartOf": [{"resource": _PARENT_URI}]},
        )
        assert _links(lines) == [(_DCT_IS_PART_OF, _PARENT_URI)]
        assert flags["archival_link_unresolved"] == 1
        assert flags["archival_link_rico"] == 0

    def test_unresolved_parent_gets_no_rdf_type(self):
        lines, _ = _run_archival(
            {"hierarchyType": "htype_035", "isPartOf": [{"resource": _PARENT_URI}]},
        )
        assert not any(l.startswith(f"<{_PARENT_URI}>") for l in lines)

    def test_top_link_to_non_archival_parent_stays_dcterms_is_part_of(self):
        repo = "http://www.deutsche-digitale-bibliothek.de/organization/" + "R" * 32
        lines, flags = _run_archival(
            {"hierarchyType": "htype_030", "isPartOf": [{"resource": repo}]},
            [{"about": repo, "hierarchyType": "htype_041"}],
        )
        assert _links(lines) == [(_DCT_IS_PART_OF, repo)]
        assert flags["archival_link_unresolved"] == 0

    def test_tektonik_collection_literal_is_not_an_archival_level(self):
        lines, flags = _run_archival(
            {"hierarchyType": "htype_030", "isPartOf": [{"resource": _PARENT_URI}]},
            [{"about": _PARENT_URI, "hierarchyType": "Tektonik_collection"}],
        )
        assert _links(lines) == [(_DCT_IS_PART_OF, _PARENT_URI)]
        assert flags["archival_link_unresolved"] == 1

    def test_missing_is_part_of_emits_no_containment(self):
        lines, flags = _run_archival(
            {"hierarchyType": "htype_034"},
            [{"about": _PARENT_URI, "hierarchyType": "htype_031"}],
        )
        assert _links(lines) == []
        assert flags["archival_link_rico"] == flags["archival_link_unresolved"] == 0

    def test_self_parent_never_gets_rico_containment(self):
        own = f"http://www.deutsche-digitale-bibliothek.de/item/{_ARCH_ID}"
        lines, flags = _run_archival(
            {"hierarchyType": "htype_034", "isPartOf": [{"resource": own}]},
            [{"about": own, "hierarchyType": "htype_031"}],
        )
        assert _links(lines) == [(_DCT_IS_PART_OF, own)]
        assert flags["archival_link_unresolved"] == 1

    def test_cycle_between_physical_things_emits_one_link_per_parent(self):
        other = "http://www.deutsche-digitale-bibliothek.de/item/" + "Q" * 32
        lines, _ = _run_archival(
            {"hierarchyType": "htype_034", "isPartOf": [{"resource": _PARENT_URI}]},
            [{"about": _PARENT_URI, "hierarchyType": "htype_031", "isPartOf": [{"resource": other}]},
             {"about": other, "hierarchyType": "htype_031", "isPartOf": [{"resource": _PARENT_URI}]}],
        )
        assert _links(lines) == [(_RICO_INCLUDED, _PARENT_URI)]

    def test_non_archival_record_containment_unchanged(self):
        lines, flags = _run_archival(
            {"hierarchyType": "htype_007", "isPartOf": [{"resource": _PARENT_URI}]},
            [{"about": _PARENT_URI, "hierarchyType": "htype_031"}],
            sector=_SPARTE002,
        )
        assert (_RICO_INCLUDED, _PARENT_URI) not in _links(lines)
        assert any(f"<{_PARENT_URI}>" in l for l in lines)
        assert flags["archival_link_rico"] == flags["archival_link_unresolved"] == 0

    def test_brief_htype_038_is_not_an_archival_level(self):
        lines, flags = _run_archival(
            {"hierarchyType": "htype_038", "isPartOf": [{"resource": _PARENT_URI}]},
            [{"about": _PARENT_URI, "hierarchyType": "htype_034"}],
        )
        assert _links(lines) == [(_DCT_IS_PART_OF, _PARENT_URI)]
        assert flags["archival_link_unresolved"] == 0


class TestArchivalNoMediaTypeClass:
    """cls-D22 decision 1: archival levels get no class from lookup_mediatype_class.csv."""

    _MANI       = MOCHO_NS + "Manifestation"
    _C10007     = "http://rdaregistry.info/Elements/c/C10007"

    def test_sector1_teil_mt003_is_rico_record_without_mocho_manifestation(self):
        lines, _ = _run_archival({"hierarchyType": "htype_035"}, mediatype=_MT003)

        assert _rdf_types(lines) == {_RICO + "Record"}

    def test_sector1_archivale_mt002_is_record_resource_without_image_manifestation(self):
        lines, _ = _run_archival({"hierarchyType": "htype_034"}, mediatype=_MT002)

        assert _rdf_types(lines) == {_RICO + "RecordResource"}

    @pytest.mark.parametrize("htype, mediatype", [("htype_035", _MT003), ("htype_034", _MT002)])
    def test_archival_record_keeps_mocho_media_type(self, htype, mediatype):
        lines, _ = _run_archival({"hierarchyType": htype}, mediatype=mediatype)

        assert any(f"<{_MOCHO_MEDIATYPE}>" in l and f"<{mediatype}>" in l for l in lines)

    def test_sector1_audio_archivale_gets_no_audio_manifestation(self):
        lines, _ = _run_archival({"hierarchyType": "htype_034"}, mediatype=_MT001)

        assert _rdf_types(lines) == {_RICO + "RecordResource"}

    def test_sector1_bestand_keeps_record_set_types(self):
        mc_map, ht_map = _load_configs()
        lines, target_class, wemi, _ = retype_entities(
            _SPARTE001, _MT003, "htype_030", [], "<urn:x>", mc_map, ht_map, {}, GRAPH_MOCHO,
        )

        assert _rdf_types(lines) == {_RICO + "RecordSet"}
        assert target_class == _RICO + "RecordSet"
        assert wemi == ""
        assert sum(_RICO + "hasRecordSetType" in l for l in lines) == 2

    def test_non_archival_sector1_text_keeps_mocho_manifestation(self):
        lines, _ = _run_archival({"hierarchyType": "htype_014"}, mediatype=_MT003)

        assert self._MANI in _rdf_types(lines)

    def test_sector1_text_without_htype_keeps_mocho_manifestation(self):
        lines, _ = _run_archival({}, mediatype=_MT003)

        assert _rdf_types(lines) == {self._MANI}

    def test_sector2_library_record_unchanged(self):
        lines, _ = _run_archival({"hierarchyType": "htype_007"}, sector=_SPARTE002, mediatype=_MT003)

        assert _rdf_types(lines) == {self._C10007}

    def test_sector4_archivale_mt002_without_htype_layer_is_manifestation(self):
        lines, _ = _run_archival({"hierarchyType": "htype_034"},
                                 sector="http://ddb.vocnet.org/sparte/sparte004", mediatype=_MT002)

        assert _rdf_types(lines) == {self._MANI}


# ── lang normalization via langcodes + IANA collection codes ─────────────────

from transform.utils import _IANA_COLLECTION_CODES, _invalid_bcp47


class TestIanaCollectionCodes:
    def test_collection_codes_loaded(self):
        assert len(_IANA_COLLECTION_CODES) > 0, "registry parse failed"

    def test_known_collective_present(self):
        for code in ("wen", "gem", "sem", "dra", "alg", "btk", "sit", "sla"):
            assert code in _IANA_COLLECTION_CODES, code

    def test_valid_individual_absent(self):
        for code in ("ger", "eng", "lat", "hsb", "dsb", "und", "zxx"):
            assert code not in _IANA_COLLECTION_CODES, code

class TestInvalidBcp47:
    def test_collective_is_invalid(self):
        for code in ("wen", "gem", "dra"):
            assert _invalid_bcp47(code), code

    def test_malformed_is_invalid(self):
        assert _invalid_bcp47("gerger")

    def test_valid_codes_not_invalid(self):
        for code in ("ger", "eng", "lat", "und", "zxx", "hsb"):
            assert not _invalid_bcp47(code), code


class TestValueToNtObjLangNorm:
    def test_wen_normalized_to_und(self):
        assert value_to_nt_obj({"$": "Janske jěchanje", "lang": "wen"}) == ['"Janske jěchanje"@und']

    def test_valid_lang_unchanged(self):
        assert value_to_nt_obj({"$": "Faust", "lang": "ger"}) == ['"Faust"@ger']

    def test_collective_to_und(self):
        assert value_to_nt_obj({"$": "some text", "lang": "gem"}) == ['"some text"@und']

    def test_malformed_to_und(self):
        assert value_to_nt_obj({"$": "text", "lang": "gerger"}) == ['"text"@und']

    def test_no_lang_unchanged(self):
        assert value_to_nt_obj({"$": "untitled"}) == ['"untitled"']

    def test_lang_coll_populated_on_collective(self):
        coll: set[str] = set()
        value_to_nt_obj({"$": "Janske jěchanje", "lang": "wen"}, lang_coll=coll)
        assert coll == {"wen"}

    def test_lang_coll_skips_malformed(self):
        coll: set[str] = set()
        value_to_nt_obj({"$": "text", "lang": "gerger"}, lang_coll=coll)
        assert coll == set()

    def test_lang_coll_empty_for_valid_lang(self):
        coll: set[str] = set()
        value_to_nt_obj({"$": "Faust", "lang": "ger"}, lang_coll=coll)
        assert coll == set()

    def test_lang_coll_none_no_crash(self):
        result = value_to_nt_obj({"$": "text", "lang": "wen"}, lang_coll=None)
        assert result == ['"text"@und']

    def test_spaced_lang_normalized_to_und(self):
        # "en en" is a DDB data-quality artifact (two URIs in about → two lang attrs joined)
        result = value_to_nt_obj({"$": "Multivolume work Volume", "lang": "en en"})
        assert result == ['"Multivolume work Volume"@und']

    def test_spaced_duplicate_lang_collected_once(self):
        coll: set[str] = set()
        value_to_nt_obj({"$": "Multivolume work Volume", "lang": "en en"}, lang_coll=coll)
        assert coll == {"en"}

    def test_leading_trailing_whitespace_stripped(self):
        result = value_to_nt_obj({"$": "Faust", "lang": " ger "})
        assert result == ['"Faust"@ger']


# ── lang_coll: only well-formed tag parts become LOC IRIs (#6) ───────────────

from collections import Counter as _Counter

from transform.constants import GRAPH_DDBEDM, GRAPH_LANG_TITLE
from transform.utils import collect_lang_codes

_ISO639_2 = "http://id.loc.gov/vocabulary/iso639-2/"
_DCT_LANG = "<http://purl.org/dc/terms/language>"


class TestCollectLangCodes:
    @staticmethod
    def _collect(lang: str) -> tuple[set[str], _Counter]:
        coll: set[str] = set()
        bad: _Counter = _Counter()
        collect_lang_codes(lang, coll, bad)
        return coll, bad

    def test_collective_code_collected(self):
        assert self._collect("wen") == ({"wen"}, _Counter())

    def test_two_letter_and_three_letter_codes_kept_as_given(self):
        assert self._collect("de")[0] == {"de"}
        assert self._collect("ger")[0] == {"ger"}

    def test_primary_subtag_only_enters_lang_coll(self):
        assert self._collect("de-DE")[0] == {"de"}

    def test_whitespace_separated_tag_split_into_codes(self):
        assert self._collect("grc lat") == ({"grc", "lat"}, _Counter())

    def test_slash_joined_tag_split_into_codes(self):
        assert self._collect("ita/eng") == ({"ita", "eng"}, _Counter())

    def test_comma_joined_tag_split_into_codes(self):
        assert self._collect("lat, grc") == ({"lat", "grc"}, _Counter())

    def test_duplicate_parts_collapse(self):
        assert self._collect("de de") == ({"de"}, _Counter())

    def test_repeated_code_dropped_and_counted(self):
        assert self._collect("gerger") == (set(), _Counter({"gerger": 1}))

    def test_language_name_dropped_and_counted(self):
        assert self._collect("Swedish") == (set(), _Counter({"Swedish": 1}))

    def test_uppercase_code_dropped(self):
        assert self._collect("GER")[0] == set()

    def test_iri_unsafe_part_dropped(self):
        assert self._collect('ger<"')[0] == set()

    def test_mixed_tag_keeps_valid_part_and_counts_invalid_part(self):
        assert self._collect("lat Latein") == ({"lat"}, _Counter({"Latein": 1}))

    def test_empty_tag_collects_nothing(self):
        assert self._collect("") == (set(), _Counter())

    def test_no_counter_no_crash(self):
        coll: set[str] = set()
        collect_lang_codes("gerger", coll)
        assert coll == set()


class TestValueToNtObjLangInvalid:
    def test_malformed_tag_counted_and_literal_tagged_und(self):
        coll: set[str] = set()
        bad: _Counter = _Counter()
        result = value_to_nt_obj({"$": "x", "lang": "gergerger"}, lang_coll=coll, lang_invalid=bad)
        assert result == ['"x"@und']
        assert coll == set()
        assert bad == _Counter({"gergerger": 1})

    def test_valid_tag_neither_collected_nor_counted(self):
        coll: set[str] = set()
        bad: _Counter = _Counter()
        assert value_to_nt_obj({"$": "x", "lang": "ger"}, lang_coll=coll, lang_invalid=bad) == ['"x"@ger']
        assert coll == set() and bad == _Counter()

    def test_empty_tag_neither_collected_nor_counted(self):
        coll: set[str] = set()
        bad: _Counter = _Counter()
        assert value_to_nt_obj({"$": "x", "lang": ""}, lang_coll=coll, lang_invalid=bad) == ['"x"']
        assert coll == set() and bad == _Counter()

    def test_whitespace_only_tag_neither_collected_nor_counted(self):
        coll: set[str] = set()
        bad: _Counter = _Counter()
        assert value_to_nt_obj({"$": "x", "lang": "  "}, lang_coll=coll, lang_invalid=bad) == ['"x"']
        assert coll == set() and bad == _Counter()

    def test_list_values_pass_counter_through(self):
        bad: _Counter = _Counter()
        value_to_nt_obj([{"$": "a", "lang": "gerger"}, {"$": "b", "lang": "gerger"}],
                        lang_coll=set(), lang_invalid=bad)
        assert bad == _Counter({"gerger": 2})


class TestTransformRecordLanguage:
    _ID = "LANGTESTID000000000000000000000X"
    _DDB = f"<http://www.deutsche-digitale-bibliothek.de/item/{_ID}>"

    def _run(self, title: dict) -> tuple[dict, dict]:
        mc_map, ht_map, at_map, cpa, lido = _fixture_configs()
        rec = {
            "properties": {"item-id": self._ID},
            "edm": {"RDF": {"ProvidedCHO": {
                "about": self._ID,
                "title": title,
                "language": "ger",
                "dcTermsLanguage": [{"resource": f"{_ISO639_2}ger", "lang": None, "$": ""}],
            }}},
        }
        streams, _werk, _dispatch, pred_info = transform_record(rec, None, mc_map, ht_map, at_map, cpa, lido)
        return streams, pred_info

    @staticmethod
    def _lang_lines(lines: list[str]) -> list[str]:
        return [l for l in lines if f" {_DCT_LANG} " in l]

    def test_dcterms_language_copied_to_ddbedm_and_mocho(self):
        streams, _ = self._run({"$": "Faust", "lang": "ger"})
        assert self._lang_lines(streams["ddbedm"]) == [
            f"{self._DDB} {_DCT_LANG} <{_ISO639_2}ger> <{GRAPH_DDBEDM}> ."
        ]
        mocho = self._lang_lines(streams["mocho"])
        assert len(mocho) == 1 and f"<{_ISO639_2}ger> <{GRAPH_MOCHO}> ." in mocho[0]

    def test_valid_tags_emit_no_lang_title_stream(self):
        streams, pred_info = self._run({"$": "Faust", "lang": "ger"})
        assert GRAPH_LANG_TITLE not in streams
        assert pred_info["lang_tag_invalid"] == _Counter()

    def test_lang_title_emits_iso639_2_iri_for_collective_code(self):
        streams, _ = self._run({"$": "Janske jěchanje", "lang": "wen"})
        assert streams[GRAPH_LANG_TITLE] == [
            f"{self._DDB} {_DCT_LANG} <{_ISO639_2}wen> <{GRAPH_LANG_TITLE}> ."
        ]

    def test_lang_title_emits_one_iri_per_split_code(self):
        streams, _ = self._run({"$": "Opera", "lang": "ita/eng"})
        objs = [l.split()[2] for l in streams[GRAPH_LANG_TITLE]]
        assert objs == [f"<{_ISO639_2}eng>", f"<{_ISO639_2}ita>"]

    def test_malformed_tag_emits_no_lang_title_and_is_counted_once(self):
        # title is seen by both the ddbedm and the mocho pass; it is counted once
        streams, pred_info = self._run({"$": "Brunnen", "lang": "gerger"})
        assert GRAPH_LANG_TITLE not in streams
        assert pred_info["lang_tag_invalid"] == _Counter({"gerger": 1})
        assert not any("iso639-2/gerger" in l for lines in streams.values() for l in lines)

    def test_dcterms_language_untouched_by_malformed_title_tag(self):
        streams, _ = self._run({"$": "Brunnen", "lang": "gerger"})
        assert len(self._lang_lines(streams["ddbedm"])) == 1
        assert len(self._lang_lines(streams["mocho"])) == 1

    def test_lang_title_never_emits_namespace_only_iri(self, monkeypatch):
        import transform.utils as tu

        def _add_empty(lang, lang_coll, lang_invalid=None):
            lang_coll.add("")

        monkeypatch.setattr(tu, "collect_lang_codes", _add_empty)
        streams, _ = self._run({"$": "x", "lang": "gerger"})
        assert GRAPH_LANG_TITLE not in streams
        assert not any(f"<{_ISO639_2}>" in l for lines in streams.values() for l in lines)


class TestMergeStatsLangTagInvalid:
    def test_shard_counts_and_top_values_summed(self, tmp_path):
        from transform.merge import _merge_stats

        paths = []
        for i, (n, top) in enumerate([(3, {"gerger": 2, "Swedish": 1}), (2, {"gerger": 2})]):
            p = tmp_path / f"s{i}-stats.json"
            p.write_text(_json.dumps({"records": {"lang_tag_invalid": n, "lang_tag_invalid_top": top}}))
            paths.append(p)
        merged = _merge_stats(paths)["records"]
        assert merged["lang_tag_invalid"] == 5
        assert merged["lang_tag_invalid_top"] == {"gerger": 4, "Swedish": 1}

    def test_old_shards_without_counter_merge_to_zero(self, tmp_path):
        from transform.merge import _merge_stats

        p = tmp_path / "old-stats.json"
        p.write_text(_json.dumps({"records": {"processed": 1}}))
        merged = _merge_stats([p])["records"]
        assert merged["lang_tag_invalid"] == 0
        assert merged["lang_tag_invalid_top"] == {}


class TestEmitProvTriplesDedup:
    _RECORD = {
        "properties": {
            "item-id":         "TESTITEMID00000000000000000000000",
            "dataset-id":      "testdataset123",
            "dataset-label":   "Test Dataset",
            "revision-id":     "1",
            "ingest-date":     "2026-01-01T00:00:00+0000",
            "mapping-version": "6.18",
        },
        "provider-info": {
            "provider-ddb-id": "PROVIDERID00000000000000000000000",
            "provider-name":   "Test Provider",
        },
    }
    _CHO_URI  = "http://www.deutsche-digitale-bibliothek.de/item/TESTITEMID00000000000000000000000"
    _GRAPH    = "http://test.example/graph/prov"
    _XSLT_URI = "urn:ddbedm:xslt:unknown:6.18"   # no source type: token unknown (draft 39 rule 4)
    _DS_URI   = "urn:ddbedm:dataset:testdataset123"
    _PROV_URI = "urn:ddbedm:provider:PROVIDERID00000000000000000000000"

    def _subjects(self, lines):
        return [nq.split(" ", 1)[0] for nq in lines]

    def test_emitted_none_emits_all(self):
        lines = emit_prov_triples(self._RECORD, self._CHO_URI, self._GRAPH, emitted=None, tokens=TOKENS)
        subjs = set(self._subjects(lines))
        assert f"<{self._XSLT_URI}>" in subjs
        assert f"<{DDB_BASE}>"       in subjs
        assert f"<{self._DS_URI}>"   in subjs
        assert f"<{self._PROV_URI}>" in subjs

    def test_emitted_dict_populated(self):
        emitted: dict[str, str] = {}
        emit_prov_triples(self._RECORD, self._CHO_URI, self._GRAPH, emitted=emitted, tokens=TOKENS)
        assert emitted.get(self._XSLT_URI) == "prov_xslt"
        assert emitted.get(DDB_BASE)       == "prov_ddb"
        assert emitted.get(self._DS_URI)   == "prov_dataset"
        assert emitted.get(self._PROV_URI) == "prov_provider"

    def test_xslt_skipped_when_emitted(self):
        lines = emit_prov_triples(
            self._RECORD, self._CHO_URI, self._GRAPH,
            emitted={self._XSLT_URI: "prov_xslt"},
        tokens=TOKENS)
        assert f"<{self._XSLT_URI}>" not in self._subjects(lines)

    def test_ddb_agent_skipped_when_emitted(self):
        lines = emit_prov_triples(
            self._RECORD, self._CHO_URI, self._GRAPH,
            emitted={DDB_BASE: "prov_ddb"},
        tokens=TOKENS)
        assert f"<{DDB_BASE}>" not in self._subjects(lines)

    def test_provider_skipped_when_emitted(self):
        lines = emit_prov_triples(
            self._RECORD, self._CHO_URI, self._GRAPH,
            emitted={self._PROV_URI: "prov_provider"},
        tokens=TOKENS)
        assert f"<{self._PROV_URI}>" not in self._subjects(lines)

    def test_dataset_skipped_when_emitted(self):
        lines = emit_prov_triples(
            self._RECORD, self._CHO_URI, self._GRAPH,
            emitted={self._DS_URI: "prov_dataset"},
        tokens=TOKENS)
        assert f"<{self._DS_URI}>" not in self._subjects(lines)

    def test_cho_linking_always_emitted(self):
        emitted = {
            self._XSLT_URI: "prov_xslt",
            DDB_BASE:        "prov_ddb",
            self._PROV_URI:  "prov_provider",
            self._DS_URI:    "prov_dataset",
        }
        lines = emit_prov_triples(self._RECORD, self._CHO_URI, self._GRAPH, emitted=emitted, tokens=TOKENS)
        cho_nt    = f"<{self._CHO_URI}>"
        cho_lines = [nq for nq in lines if nq.startswith(cho_nt)]
        predicates = {
            nq.split("> <", 1)[1].split(">", 1)[0]
            for nq in cho_lines if "> <" in nq
        }
        # draft 39 rule 1: the edm-set carries the attribution; no href, so no wasDerivedFrom
        assert "http://purl.org/dc/terms/isPartOf"         in predicates
        assert "http://www.w3.org/ns/prov#generatedAtTime" in predicates
        assert "http://www.w3.org/ns/prov#wasAttributedTo" not in predicates

    # ── URN format tests ──────────────────────────────────────────────────────

    def test_xslt_uri_short_prefix(self):
        lines = emit_prov_triples(self._RECORD, self._CHO_URI, self._GRAPH, tokens=TOKENS)
        assert any("urn:ddbedm:xslt:unknown:6.18" in nq for nq in lines)
        assert not any("urn:ddbedm:properties:mapping-version" in nq for nq in lines)

    def test_dataset_uri_short_prefix(self):
        lines = emit_prov_triples(self._RECORD, self._CHO_URI, self._GRAPH, tokens=TOKENS)
        assert any("urn:ddbedm:dataset:testdataset123" in nq for nq in lines)
        assert not any("urn:ddbedm:properties:dataset-id" in nq for nq in lines)

    def test_provider_uri_short_prefix(self):
        lines = emit_prov_triples(self._RECORD, self._CHO_URI, self._GRAPH, tokens=TOKENS)
        assert any("urn:ddbedm:provider:PROVIDERID00000000000000000000000" in nq for nq in lines)
        assert not any("urn:ddbedm:provider-info:provider-ddb-id" in nq for nq in lines)

    def test_prov_uris_no_collision_with_entity_bare_id(self):
        # DDB bare IDs are 32-char alphanumeric — prov URNs use typed prefixes with colons
        # so urn:ddbedm:provider:X and urn:ddbedm:X are distinct
        lines = emit_prov_triples(self._RECORD, self._CHO_URI, self._GRAPH, tokens=TOKENS)
        prov_subjects = {nq.split(" ", 1)[0] for nq in lines
                         if nq.startswith("<urn:ddbedm:")}
        for s in prov_subjects:
            # every prov URN must carry a type segment (provider:, dataset:, xslt:)
            inner = s[len("<urn:ddbedm:"):-1]
            assert ":" in inner, f"prov URN missing type prefix: {s}"


class TestEmitDdbedmTriplesDedup:
    _GRAPH = "http://test.example/graph/ddbedm"

    def _rdf_with(self, entity_type: str, about: str) -> dict:
        return {entity_type: {"about": about, "prefLabel": [{"$": "Test Label", "lang": "de"}]}}

    def test_agent_skipped_when_emitted(self):
        uri     = "http://d-nb.info/gnd/118540238"
        lines, *_ = emit_ddbedm_triples(
            self._rdf_with("Agent", uri), self._GRAPH,
            emitted={uri: "edm_agent"},
        )
        assert not any(f"<{uri}>" in nq for nq in lines)

    def test_place_skipped_when_emitted(self):
        uri     = "http://d-nb.info/gnd/4044283-4"
        lines, *_ = emit_ddbedm_triples(
            self._rdf_with("Place", uri), self._GRAPH,
            emitted={uri: "edm_place"},
        )
        assert not any(f"<{uri}>" in nq for nq in lines)

    def test_concept_skipped_when_emitted(self):
        uri     = "http://d-nb.info/gnd/4020531-9"
        lines, *_ = emit_ddbedm_triples(
            self._rdf_with("Concept", uri), self._GRAPH,
            emitted={uri: "skos_concept"},
        )
        assert not any(f"<{uri}>" in nq for nq in lines)

    def test_timespan_skipped_when_emitted(self):
        uri     = "http://d-nb.info/gnd/4806547-9"
        lines, *_ = emit_ddbedm_triples(
            self._rdf_with("TimeSpan", uri), self._GRAPH,
            emitted={uri: "edm_timespan"},
        )
        assert not any(f"<{uri}>" in nq for nq in lines)

    def test_provided_cho_never_skipped(self):
        cho_uri = "http://www.deutsche-digitale-bibliothek.de/item/ABCABC"
        lines, *_ = emit_ddbedm_triples(
            {"ProvidedCHO": {"about": cho_uri}}, self._GRAPH,
            emitted={cho_uri: "edm_agent"},  # present in dict but not a dedup type
        )
        assert any(f"<{cho_uri}>" in nq for nq in lines)

    def test_emitted_none_emits_all(self):
        uri     = "http://d-nb.info/gnd/118540238"
        lines, *_ = emit_ddbedm_triples(
            self._rdf_with("Agent", uri), self._GRAPH, emitted=None,
        )
        assert any(f"<{uri}>" in nq for nq in lines)

    def test_second_record_shares_agent(self):
        uri     = "http://d-nb.info/gnd/118540238"
        emitted: dict[str, str] = {}
        rdf = self._rdf_with("Agent", uri)
        lines1, *_ = emit_ddbedm_triples(rdf, self._GRAPH, emitted=emitted)
        lines2, *_ = emit_ddbedm_triples(rdf, self._GRAPH, emitted=emitted)
        assert len([nq for nq in lines1 if f"<{uri}>" in nq]) > 0
        assert len([nq for nq in lines2 if f"<{uri}>" in nq]) == 0

    def test_emitted_dict_populated_with_type(self):
        uri     = "http://d-nb.info/gnd/118540238"
        emitted: dict[str, str] = {}
        emit_ddbedm_triples(self._rdf_with("Agent", uri), self._GRAPH, emitted=emitted)
        assert emitted.get(uri) == "edm_agent"


# ── coord_to_nt_obj / edm:Place coordinates in graph/ddbedm (gemea #11) ───────

_XSD_FLOAT = "http://www.w3.org/2001/XMLSchema#float"
_WGS84     = "http://www.w3.org/2003/01/geo/wgs84_pos#"


class TestCoordToNtObj:
    def test_json_float_keeps_lexical_form(self):
        assert coord_to_nt_obj(50.13104, _XSD_FLOAT) == [f'"50.13104"^^<{_XSD_FLOAT}>']

    def test_json_int(self):
        assert coord_to_nt_obj(51, _XSD_FLOAT) == [f'"51"^^<{_XSD_FLOAT}>']

    def test_numeric_string_trimmed(self):
        assert coord_to_nt_obj(" 8.68375 ", _XSD_FLOAT) == [f'"8.68375"^^<{_XSD_FLOAT}>']

    def test_dollar_dict(self):
        assert coord_to_nt_obj({"$": "-12.5"}, _XSD_FLOAT) == [f'"-12.5"^^<{_XSD_FLOAT}>']

    def test_comma_decimal_normalised_to_point(self):
        assert coord_to_nt_obj("50,9", _XSD_FLOAT) == [f'"50.9"^^<{_XSD_FLOAT}>']

    def test_null_and_empty_give_nothing_and_no_count(self):
        ctr: Counter = Counter()
        assert coord_to_nt_obj(None, _XSD_FLOAT, ctr) == []
        assert coord_to_nt_obj("  ", _XSD_FLOAT, ctr) == []
        assert coord_to_nt_obj({"$": None}, _XSD_FLOAT, ctr) == []
        assert ctr["coord_invalid"] == 0

    @pytest.mark.parametrize("bad", [
        "N 52°22'13''", "abc", "1,2,3", "50.1,2", "nan", "inf", "1_000",
        True, float("nan"), float("inf"), {"resource": "http://example.org/x"},
    ])
    def test_invalid_value_skipped_and_counted(self, bad):
        ctr: Counter = Counter()
        assert coord_to_nt_obj(bad, _XSD_FLOAT, ctr) == []
        assert ctr["coord_invalid"] == 1

    def test_list_flattened(self):
        result = coord_to_nt_obj([1.5, "2.5"], _XSD_FLOAT)
        assert result == [f'"1.5"^^<{_XSD_FLOAT}>', f'"2.5"^^<{_XSD_FLOAT}>']

    def test_out_of_range_passed_through_and_counted(self):
        ctr: Counter = Counter()
        assert coord_to_nt_obj("91.2", _XSD_FLOAT, ctr, 90.0) == [f'"91.2"^^<{_XSD_FLOAT}>']
        assert ctr["coord_out_of_range"] == 1

    def test_in_range_not_counted(self):
        ctr: Counter = Counter()
        coord_to_nt_obj(-90, _XSD_FLOAT, ctr, 90.0)
        assert ctr["coord_out_of_range"] == 0


class TestEmitDdbedmPlaceCoordinates:
    _GRAPH = "http://test.example/graph/ddbedm"
    _BARE  = "V3GUD6CDMBTPBVAMQFRJCKBXZ5VAJ7NG"
    _URN   = f"urn:ddbedm:{_BARE}"

    def _place(self, about: str | None = None, **coords: object) -> dict:
        place: dict = {"about": about or self._BARE,
                       "prefLabel": [{"$": "Deutsche Nationalbibliothek", "lang": "de"}]}
        place.update(coords)
        return place

    def _coord_lines(self, lines: list[str]) -> list[str]:
        return [nq for nq in lines if _WGS84 in nq]

    def test_numeric_lat_long_emitted_as_xsd_float(self):
        rdf = {"Place": [self._place(lat=50.13104, long=8.68375, alt=None)]}
        lines, *_ = emit_ddbedm_triples(rdf, self._GRAPH)
        assert self._coord_lines(lines) == [
            f'<{self._URN}> <{_WGS84}lat> "50.13104"^^<{_XSD_FLOAT}> <{self._GRAPH}> .',
            f'<{self._URN}> <{_WGS84}long> "8.68375"^^<{_XSD_FLOAT}> <{self._GRAPH}> .',
        ]

    def test_numeric_string_coordinates_emitted_as_xsd_float(self):
        rdf = {"Place": [self._place(lat="51.32202", long="12.39623")]}
        lines, *_ = emit_ddbedm_triples(rdf, self._GRAPH)
        assert f'"51.32202"^^<{_XSD_FLOAT}>' in self._coord_lines(lines)[0]
        assert f'"12.39623"^^<{_XSD_FLOAT}>' in self._coord_lines(lines)[1]

    def test_missing_or_null_alt_emits_no_alt_triple(self):
        for place in (self._place(lat=1.0, long=2.0), self._place(lat=1.0, long=2.0, alt=None)):
            lines, *_ = emit_ddbedm_triples({"Place": [place]}, self._GRAPH)
            assert not any(f"<{_WGS84}alt>" in nq for nq in lines)

    def test_alt_emitted_when_present(self):
        rdf = {"Place": [self._place(lat=1.0, long=2.0, alt="112.5")]}
        lines, *_ = emit_ddbedm_triples(rdf, self._GRAPH)
        assert any(f'<{_WGS84}alt> "112.5"^^<{_XSD_FLOAT}>' in nq for nq in lines)

    def test_comma_decimal_normalised_to_point(self):
        rdf = {"Place": [self._place(lat="50,9", long="7,2")]}
        lines, *_ = emit_ddbedm_triples(rdf, self._GRAPH)
        objs = [nq.split(" ", 2)[2] for nq in self._coord_lines(lines)]
        assert objs[0].startswith(f'"50.9"^^<{_XSD_FLOAT}>')
        assert objs[1].startswith(f'"7.2"^^<{_XSD_FLOAT}>')

    def test_non_numeric_coordinate_skipped_and_counted(self):
        rdf = {"Place": [self._place(lat="N 52°22'13''", long=9.72007)]}
        lines, _, pred_ctr, sani_ctr = emit_ddbedm_triples(rdf, self._GRAPH)
        assert not any(f"<{_WGS84}lat>" in nq for nq in lines)
        assert any(f"<{_WGS84}long>" in nq for nq in lines)
        assert sani_ctr["coord_invalid"] == 1
        assert "wgs84_pos:lat" not in pred_ctr

    def test_swapped_coordinates_passed_through_as_delivered(self):
        # s3 delivers lat/long swapped; the transform does not correct them
        rdf = {"Place": [self._place(lat=8.038745, long=49.606167)]}
        lines, *_ = emit_ddbedm_triples(rdf, self._GRAPH)
        assert any(f'<{_WGS84}lat> "8.038745"^^' in nq for nq in lines)
        assert any(f'<{_WGS84}long> "49.606167"^^' in nq for nq in lines)

    def test_out_of_range_coordinate_passed_through_and_counted(self):
        rdf = {"Place": [self._place(lat=95.0, long=200.0)]}
        lines, _, _, sani_ctr = emit_ddbedm_triples(rdf, self._GRAPH)
        assert len(self._coord_lines(lines)) == 2
        assert sani_ctr["coord_out_of_range"] == 2

    def test_place_without_coordinates_output_unchanged(self):
        place = self._place()
        with_nulls = self._place(lat=None, long=None, alt=None)
        lines_plain, *_ = emit_ddbedm_triples({"Place": [place]}, self._GRAPH)
        lines_nulls, *_ = emit_ddbedm_triples({"Place": [with_nulls]}, self._GRAPH)
        assert lines_plain == lines_nulls
        assert self._coord_lines(lines_plain) == []

    def test_several_places_each_get_own_coordinates(self):
        rdf = {"Place": [
            self._place("http://d-nb.info/gnd/4023349-2", lat=52.38142, long=9.72007),
            self._place("http://d-nb.info/gnd/4015299-6", lat=49.59689, long=11.006391),
        ]}
        lines, *_ = emit_ddbedm_triples(rdf, self._GRAPH)
        coords = self._coord_lines(lines)
        assert len(coords) == 4
        assert any(nq.startswith("<http://d-nb.info/gnd/4023349-2>") and '"52.38142"' in nq for nq in coords)
        assert any(nq.startswith("<http://d-nb.info/gnd/4015299-6>") and '"49.59689"' in nq for nq in coords)

    def test_shared_place_id_first_description_wins(self):
        # Pins the current first-wins dedup: a later record's coordinates are dropped (gemea #15).
        uri = "http://d-nb.info/gnd/4018118-2"
        emitted: dict[str, str] = {}
        first  = {"Place": [self._place(uri)]}
        second = {"Place": [self._place(uri, lat=50.13104, long=8.68375)]}
        lines1, *_ = emit_ddbedm_triples(first,  self._GRAPH, emitted=emitted)
        lines2, *_ = emit_ddbedm_triples(second, self._GRAPH, emitted=emitted)
        assert self._coord_lines(lines1) == []
        assert lines2 == []

    def test_coordinate_predicates_counted_in_pred_ctr(self):
        rdf = {"Place": [self._place(lat=50.13104, long=8.68375)]}
        _, _, pred_ctr, _ = emit_ddbedm_triples(rdf, self._GRAPH)
        assert pred_ctr["wgs84_pos:lat"] == 1
        assert pred_ctr["wgs84_pos:long"] == 1

    def test_lat_key_on_other_entity_stays_untyped(self):
        # Only edm:Place keys are typed; no other entity type carries lat in the corpus.
        rdf = {"Agent": [{"about": "http://d-nb.info/gnd/118540238", "lat": "50.1"}]}
        lines, *_ = emit_ddbedm_triples(rdf, self._GRAPH)
        assert any(f'<{_WGS84}lat> "50.1" ' in nq for nq in lines)

    def test_mocho_graph_has_no_coordinates(self):
        mc_map, ht_map, at_map, cpa, lido = _fixture_configs()
        with open(_FIXTURES / "bare_id.json", encoding="utf-8") as f:
            rec = _json.load(f)
        rdf = rec["edm"]["RDF"]
        rdf["Place"] = coerce_list(rdf.get("Place")) + [self._place(lat=50.13104, long=8.68375)]
        streams, _, _, pred_info = transform_record(rec, None, mc_map, ht_map, at_map, cpa, lido)
        assert any(_WGS84 in nq for nq in streams["ddbedm"])
        assert not any(_WGS84 in nq for nq in streams.get("mocho", []))
        assert pred_info["coord_invalid"] == 0
        assert pred_info["coord_out_of_range"] == 0


# ── emit_prov_triples — dcterms:references as DDB item IRI ──

class TestEmitProvReferences:
    _ITEM  = "TESTITEMID00000000000000000000000"
    _OTHER = "OTHERITEM000000000000000000000000"
    _CHO   = f"http://www.deutsche-digitale-bibliothek.de/item/{_ITEM}"
    _REF_P = "<http://purl.org/dc/terms/references>"

    def _record(self, ref):
        rec = {"properties": {"item-id": self._ITEM}}
        if ref is not None:
            rec["source"] = {"description": {"record": {"ref": ref, "href": f"/items/{ref}/source/record"}}}
        return rec

    def _references(self, lines):
        return [nq for nq in lines if f" {self._REF_P} " in nq]

    def test_other_item_ref_is_ddb_item_iri(self):
        lines = emit_prov_triples(self._record(self._OTHER), self._CHO, GRAPH_PROV, tokens=TOKENS)

        refs = self._references(lines)
        assert len(refs) == 1
        assert f"{self._REF_P} <http://www.deutsche-digitale-bibliothek.de/item/{self._OTHER}> " in refs[0]

    def test_self_reference_is_dropped(self):
        # D19 item 3 (draft 39 rule 1): no dcterms:references when ref = item-id
        lines = emit_prov_triples(self._record(self._ITEM), self._CHO, GRAPH_PROV, tokens=TOKENS)

        assert self._references(lines) == []

    def test_no_source_ref_emits_no_references(self):
        lines = emit_prov_triples(self._record(None), self._CHO, GRAPH_PROV, tokens=TOKENS)

        assert self._references(lines) == []

    def test_old_ddb_literal_is_gone(self):
        lines = emit_prov_triples(self._record(self._OTHER), self._CHO, GRAPH_PROV, tokens=TOKENS)

        assert not any('"ddb:' in nq for nq in lines)


# ── hierarchyType per graph: mocho object property, ddbedm literal passthrough (gemea #25) ──

class TestHierarchyTypeGraphs:
    _ID = "HTYPETEST0000000000000000000000X"

    def _streams(self, htype: str) -> dict[str, list[str]]:
        from transform.loaders import load_class_prop_alignment, load_lido_event_types
        mc_map = load_mediatype_class(_CONFIG / "lookup_mediatype_class.csv")
        ht_map = load_htype_map(_CONFIG / "lookup_htype_doco_rico.csv")
        at_map = load_audio_type2class(_CONFIG / "audio_type2class.json")
        cpa = load_class_prop_alignment(_CONFIG / "lookup_class_prop_alignment.csv")
        lido = load_lido_event_types(_CONFIG / "lido_event_types.csv")
        rec = {
            "properties": {"item-id": self._ID},
            "edm": {"RDF": {
                "ProvidedCHO": {"about": self._ID, "hierarchyType": htype},
                "Concept": [{"about": _SPARTE002}, {"about": _MT003}],
            }},
        }
        streams, *_ = transform_record(rec, None, mc_map, ht_map, at_map, cpa, lido)
        return streams

    def test_mocho_graph_has_no_ddb_hierarchy_type(self) -> None:
        mocho = self._streams("htype_007 htype_020")["mocho"]

        assert not any(_DDB_HIERARCHY_TYPE_NT in nq for nq in mocho)
        htype_objs = sorted(nq.split()[2] for nq in mocho if f"<{MOCHO_HIERARCHY_TYPE}>" in nq)
        assert htype_objs == [f"<{_HTYPE_PREFIX}ht007>", f"<{_HTYPE_PREFIX}ht020>"]

    def test_ddbedm_keeps_source_code_as_literal(self) -> None:
        """ddbedm passes the source value through unchanged: one plain literal, no IRI object."""
        ddbedm = [nq for nq in self._streams("htype_007 htype_020")["ddbedm"] if _DDB_HIERARCHY_TYPE_NT in nq]

        assert len(ddbedm) == 1
        assert f' {_DDB_HIERARCHY_TYPE_NT} "htype_007 htype_020" ' in ddbedm[0]
        assert MOCHO_HIERARCHY_TYPE not in " ".join(self._streams("htype_018")["ddbedm"])


# ── ddbedm passthrough: unmapped keys under the DDB-EDM fallback (gemea #14) ───

_DDBEDM_G = "http://test.example/graph/ddbedm"
_DDBEDM_FB = "http://www.deutsche-digitale-bibliothek.de/edm/"
_DCTERMS_SUBJECT_NT = "<http://purl.org/dc/terms/subject>"


def _ddbedm(rdf: dict[str, Any]) -> tuple[list[str], Counter[str], Counter[str], Counter[str], Counter[str]]:
    """Run emit_ddbedm_triples with all #14 counters; return (lines, preds, unmapped, unemittable, extra)."""
    unmapped: Counter[str] = Counter()
    unemittable: Counter[str] = Counter()
    extra: Counter[str] = Counter()
    lines, _, preds, _ = emit_ddbedm_triples(
        rdf, _DDBEDM_G, unmapped=unmapped, unemittable=unemittable, subject_extra=extra,
    )
    return lines, preds, unmapped, unemittable, extra


class TestEmitDdbedmUnmappedKeys:
    _CHO = _DDB_ITEM + "U" * 32

    def _cho(self, **fields: Any) -> dict[str, Any]:
        return {"ProvidedCHO": {"about": "U" * 32, **fields}}

    def test_unknown_key_emitted_under_ddbedm_namespace(self) -> None:
        lines, preds, *_ = _ddbedm(self._cho(fooBar="x"))

        assert f'<{self._CHO}> <{_DDBEDM_FB}fooBar> "x" <{_DDBEDM_G}> .' in lines
        assert preds["ddb:edm/fooBar"] == 1  # _to_curie picks the shorter ddb: prefix, as for hierarchyType

    def test_unknown_key_counted_per_entity_type_and_key(self) -> None:
        rdf = self._cho(fooBar=["a", "b"])
        rdf["Place"] = {"about": "http://example.org/p1", "fooBar": "c",
                        "bazQux": {"resource": "http://example.org/r"}}

        _, _, unmapped, unemittable, _ = _ddbedm(rdf)

        assert unmapped == {"ProvidedCHO.fooBar": 2, "Place.fooBar": 1, "Place.bazQux": 1}
        assert unemittable == {}

    def test_resource_value_of_unknown_key_stays_iri(self) -> None:
        lines, *_ = _ddbedm(self._cho(fooBar={"resource": "http://example.org/r"}))

        assert any(f"<{_DDBEDM_FB}fooBar> <http://example.org/r> " in l for l in lines)

    def test_created_temporal_dcPublisher_mapped_to_dc_predicates(self) -> None:
        lines, _, unmapped, *_ = _ddbedm(self._cho(created="1808", temporal="19. Jh.", dcPublisher="Cotta"))

        assert any('<http://purl.org/dc/terms/created> "1808"' in l for l in lines)
        assert any('<http://purl.org/dc/terms/temporal> "19. Jh."' in l for l in lines)
        assert any('<http://purl.org/dc/elements/1.1/publisher> "Cotta"' in l for l in lines)
        assert unmapped == {}

    def test_scalar_values_become_plain_literals(self) -> None:
        lines, _, unmapped, *_ = _ddbedm(self._cho(count=3, ratio=0.5, flag=True, off=False))

        assert any(f'<{_DDBEDM_FB}count> "3" ' in l for l in lines)
        assert any(f'<{_DDBEDM_FB}ratio> "0.5" ' in l for l in lines)
        assert any(f'<{_DDBEDM_FB}flag> "true" ' in l for l in lines)
        assert any(f'<{_DDBEDM_FB}off> "false" ' in l for l in lines)
        assert unmapped["ProvidedCHO.flag"] == 1

    def test_nested_dict_without_resource_or_dollar_counted_unemittable(self) -> None:
        lines, _, unmapped, unemittable, _ = _ddbedm(self._cho(nested={"inner": {"deep": "x"}}))

        assert not any("nested" in l for l in lines)
        assert unmapped == {}
        assert unemittable == {"ProvidedCHO.nested": 1}

    def test_list_mixing_emittable_and_nested_counts_each_item(self) -> None:
        lines, _, unmapped, unemittable, _ = _ddbedm(self._cho(mixed=["a", {"inner": "x"}]))

        assert sum(f"<{_DDBEDM_FB}mixed>" in l for l in lines) == 1
        assert unmapped == {"ProvidedCHO.mixed": 1}
        assert unemittable == {"ProvidedCHO.mixed": 1}

    def test_empty_string_and_empty_list_values_not_counted(self) -> None:
        lines, _, unmapped, unemittable, _ = _ddbedm(
            self._cho(a="", b=[], c=None, d={"resource": None, "$": ""}, e={}))

        assert not any(_DDBEDM_FB in l for l in lines)
        assert unmapped == {}
        assert unemittable == {}

    def test_unsafe_key_chars_sanitised_in_fallback_iri(self) -> None:
        lines, _, unmapped, *_ = _ddbedm(self._cho(**{"odd key<x>": "v"}))

        line = next(l for l in lines if '"v"' in l)
        assert f"<{_DDBEDM_FB}odd%20key%3Cx%3E>" in line
        assert unmapped == {"ProvidedCHO.odd key<x>": 1}

    def test_counters_optional(self) -> None:
        lines, *_ = emit_ddbedm_triples(self._cho(fooBar="x"), _DDBEDM_G)

        assert any(f"<{_DDBEDM_FB}fooBar>" in l for l in lines)

    def test_deduped_entity_fallback_counted_once(self) -> None:
        rdf = {"Agent": {"about": "http://d-nb.info/gnd/118540238", "fooBar": "x"}}
        emitted: dict[str, str] = {}
        unmapped: Counter[str] = Counter()
        emit_ddbedm_triples(rdf, _DDBEDM_G, emitted=emitted, unmapped=unmapped)
        emit_ddbedm_triples(rdf, _DDBEDM_G, emitted=emitted, unmapped=unmapped)

        assert unmapped == {"Agent.fooBar": 1}

    def test_dcTermSubject_not_emitted_and_extra_values_counted(self) -> None:
        same = {"resource": "http://d-nb.info/gnd/4020531-9"}
        new = {"resource": "http://d-nb.info/gnd/4045791-6"}
        lines, _, unmapped, _, extra = _ddbedm(self._cho(dcTermsSubject=[same], dcTermSubject=[same, new]))

        assert sum(_DCTERMS_SUBJECT_NT in l for l in lines) == 1
        assert not any("dcTermSubject" in l for l in lines)
        assert unmapped == {}
        assert extra == {"<http://d-nb.info/gnd/4045791-6>": 1}

    def test_dcTermSubject_identical_bare_ids_count_nothing(self) -> None:
        same = {"resource": "J" * 32}
        rdf = self._cho(dcTermsSubject=[same], dcTermSubject=[same])
        rdf["Concept"] = {"about": "J" * 32}

        *_, extra = _ddbedm(rdf)

        assert extra == {}

    def test_dcTermSubject_without_dcTermsSubject_all_extra(self) -> None:
        *_, extra = _ddbedm(self._cho(dcTermSubject={"$": "Porträt", "lang": "de"}))

        assert extra == {'"Porträt"@de': 1}

    def test_record_without_new_keys_output_unchanged(self) -> None:
        rdf = self._cho(title={"$": "Faust", "lang": "de"}, issued="1808")
        plain, *_ = emit_ddbedm_triples(rdf, _DDBEDM_G)
        lines, _, unmapped, unemittable, extra = _ddbedm(rdf)

        assert lines == plain
        assert not (unmapped or unemittable or extra)


class TestTransformRecordUnmappedKeys:
    _ID = "UNMAPPEDTEST000000000000000000XX"

    def _run(self, **cho_fields: Any) -> tuple[dict[str, list[str]], dict[str, Any]]:
        from transform.loaders import load_class_prop_alignment, load_lido_event_types
        rec = {
            "properties": {"item-id": self._ID},
            "edm": {"RDF": {
                "ProvidedCHO": {"about": self._ID, "title": {"$": "Faust", "lang": "de"}, **cho_fields},
                "Concept": [{"about": _SPARTE002}, {"about": _MT003}],
            }},
        }
        streams, _, _, pred_info = transform_record(
            rec, None,
            load_mediatype_class(_CONFIG / "lookup_mediatype_class.csv"),
            load_htype_map(_CONFIG / "lookup_htype_doco_rico.csv"),
            load_audio_type2class(_CONFIG / "audio_type2class.json"),
            load_class_prop_alignment(_CONFIG / "lookup_class_prop_alignment.csv"),
            load_lido_event_types(_CONFIG / "lido_event_types.csv"),
        )
        return streams, pred_info

    def test_key_in_some_records_only_counts_those_records(self) -> None:
        _, with_key = self._run(fooBar="x")
        _, without = self._run()

        assert with_key["ddbedm_unmapped_keys"] == {"ProvidedCHO.fooBar": 1}
        assert without["ddbedm_unmapped_keys"] == {}

    def test_mocho_graph_unchanged_for_record_with_new_keys(self) -> None:
        # dcPublisher is left out: since sprint-01 draft 48 (#57, #21) it reaches graph/mocho on purpose.
        base, _ = self._run()
        new, info = self._run(fooBar="x", created="1808", temporal="19. Jh.",
                              dcTermSubject={"resource": "http://d-nb.info/gnd/4045791-6"})

        assert sorted(new["mocho"]) == sorted(base["mocho"])
        assert len(new["ddbedm"]) == len(base["ddbedm"]) + 3
        assert info["ddbedm_dcTermSubject_extra"] == {"<http://d-nb.info/gnd/4045791-6>": 1}


class TestMergeStatsUnmappedKeys:
    def _shards(self, tmp_path: Path) -> list[Path]:
        paths = []
        for i, (keys, extra_n, top) in enumerate([
            ({"ProvidedCHO.fooBar": 2}, 1, {"<http://x/a>": 1}),
            ({"ProvidedCHO.fooBar": 1, "Place.baz": 4}, 2, {"<http://x/a>": 2}),
        ]):
            p = tmp_path / f"s{i}-stats.json"
            p.write_text(_json.dumps({
                "ddbedm_unmapped_keys": keys,
                "ddbedm_unmapped_unemittable": {"Place.nested": i + 1},
                "ddbedm_dcTermSubject_extra": {"values": extra_n, "top": top},
            }))
            paths.append(p)
        return paths

    def test_merge_sums_unmapped_maps(self, tmp_path: Path) -> None:
        from transform.merge import _merge_stats

        merged = _merge_stats(self._shards(tmp_path))
        assert merged["ddbedm_unmapped_keys"] == {"Place.baz": 4, "ProvidedCHO.fooBar": 3}
        assert merged["ddbedm_unmapped_unemittable"] == {"Place.nested": 3}
        assert merged["ddbedm_dcTermSubject_extra"] == {"values": 3, "top": {"<http://x/a>": 3}}

    def test_tools_merge_stats_sums_unmapped_maps(self, tmp_path: Path) -> None:
        from transform.tools import merge_stats

        merged = merge_stats.merge(self._shards(tmp_path))
        assert merged["ddbedm_unmapped_keys"] == {"Place.baz": 4, "ProvidedCHO.fooBar": 3}
        assert merged["ddbedm_dcTermSubject_extra"] == {"values": 3, "top": {"<http://x/a>": 3}}

    def test_old_shards_without_maps_merge_to_empty(self, tmp_path: Path) -> None:
        from transform.merge import _merge_stats

        p = tmp_path / "old-stats.json"
        p.write_text(_json.dumps({"records": {"processed": 1}}))
        merged = _merge_stats([p])
        assert merged["ddbedm_unmapped_keys"] == {}
        assert merged["ddbedm_dcTermSubject_extra"] == {"values": 0, "top": {}}


# ── Draft 43: blank inside a URI value (CORTEX-08 space in URI), rules R1–R7 ──

_GND = "http://d-nb.info/gnd/"


class TestSplitUriValueDraft43:
    """split_uri_value repairs a URI broken by a blank; first matching rule wins (draft 43 §2.1)."""

    @pytest.mark.parametrize("raw, expected, rule", [
        (f"{_GND}118621041 118621041", [f"{_GND}118621041"], "uri_blank_r1_id_repeated"),
        ("http://www.bildindex.de/bilder/d/fm38594 fm38594", ["http://www.bildindex.de/bilder/d/fm38594"],
         "uri_blank_r1_id_repeated"),
        (f"{_GND}GND 119264218", [f"{_GND}119264218"], "uri_blank_r2_gnd_prefix_id"),
        (f"{_GND} 118816691", [f"{_GND}118816691"], "uri_blank_r2_gnd_prefix_id"),
        (f"{_GND}12 37702739", [f"{_GND}1237702739"], "uri_blank_r3_gnd_id_joined"),
        (f"{_GND}119398907 17428277X", [f"{_GND}119398907", f"{_GND}17428277X"], "uri_blank_r4_gnd_two_ids"),
        (f"{_GND}118560093 (Person K)", [f"{_GND}118560093"], "uri_blank_r5_gnd_text_dropped"),
        (f"{_GND}118522590 & akl_10174275", [f"{_GND}118522590"], "uri_blank_r5_gnd_text_dropped"),
        ("https://www.smb.museum/ikmk/object?id=18285105 (Interaktiver Münzkatalog)",
         ["https://www.smb.museum/ikmk/object?id=18285105"], "uri_blank_r6_note_dropped"),
        ("https://doi.org/10.17192/eb2010.0001 (doi)", ["https://doi.org/10.17192/eb2010.0001"],
         "uri_blank_r6_note_dropped"),
        ("http://example.org/lido/18 Tf 3", ["http://example.org/lido/18%20Tf%203"], "uri_blank_r7_escaped"),
        ("http://example.org/Totenzettel/DE_2187_TZ_3318 (kein TZ).jpg",
         ["http://example.org/Totenzettel/DE_2187_TZ_3318%20(kein%20TZ).jpg"], "uri_blank_r7_escaped"),
    ])
    def test_rule(self, raw: str, expected: list[str], rule: str) -> None:
        ctr: Counter[str] = Counter()
        assert split_uri_value(raw, ctr) == expected
        assert ctr == Counter({rule: 1})

    def test_two_absolute_uris_stay_two_values(self) -> None:
        ctr: Counter[str] = Counter()
        assert split_uri_value("https://a/1 https://b/2", ctr) == ["https://a/1", "https://b/2"]
        assert not ctr

    def test_each_broken_uri_of_several_is_repaired(self) -> None:
        assert split_uri_value(f"{_GND}1 1 http://x/a b") == [f"{_GND}1", "http://x/a%20b"]

    def test_leading_and_trailing_blanks_are_trimmed_without_a_rule(self) -> None:
        ctr: Counter[str] = Counter()
        assert split_uri_value("  http://x/a  ", ctr) == ["http://x/a"]
        assert not ctr

    def test_bare_ids_stay_separate_values(self) -> None:
        assert split_uri_value(f"{'A' * 32} {'B' * 32}") == ["A" * 32, "B" * 32]

    def test_empty(self) -> None:
        assert split_uri_value("   ") == []

    def test_r7_leaves_other_whitespace_to_the_sanitiser(self) -> None:
        assert value_to_nt_obj({"resource": "http://x/a\tb c"}) == ["<http://x/a%09b%20c>"]


class TestPassthroughDraft43:
    """Record F3VJO6QILRI2YQ3WMZQBM6HXIIXERDQE (s5), its subject and agent shape as in draft 43 §1.

    Built by hand from the draft's example (the record JSON is not saved locally); the expected
    lines follow quality/shacl/fixtures/cortex-08-fixed.ttl for the Taut agent.
    """
    _CHO = "F3VJO6QILRI2YQ3WMZQBM6HXIIXERDQE"

    def _rdf(self) -> dict[str, Any]:
        subjects = [{"resource": f"{_GND}118621041 118621041"}, {"resource": f"{_GND}118805924 118805924"},
                    {"resource": f"{_GND}118582321"}]
        return {
            "ProvidedCHO": {"about": _DDB_ITEM + self._CHO, "dcSubject": subjects, "dcTermsSubject": subjects},
            "Agent": [{"about": f"{_GND}118621041 118621041",
                       "prefLabel": {"$": "EntwurfTaut, BrunoArchitekt, Stadtplaner11862104170131664118621041",
                                     "lang": "ger"}}],
        }

    def test_no_urn_no_relative_same_as_and_gnd_links_only(self) -> None:
        lines, _, _, sani = emit_ddbedm_triples(self._rdf(), "https://test/graph")
        text = "\n".join(lines)
        assert "urn:ddbedm:118621041" not in text and "urn:ddbedm:118805924" not in text
        assert "owl#sameAs" not in text
        cho = f"<{_DDB_ITEM}{self._CHO}>"
        for pred in ("http://purl.org/dc/elements/1.1/subject", "http://purl.org/dc/terms/subject"):
            objects = sorted(l.split()[2] for l in lines if l.startswith(f"{cho} <{pred}>"))
            assert objects == [f"<{_GND}118582321>", f"<{_GND}118621041>", f"<{_GND}118805924>"]
        assert any(l.startswith(f"<{_GND}118621041> <http://www.w3.org/1999/02/22-rdf-syntax-ns#type>")
                   for l in lines)
        assert sani["uri_blank_r1_id_repeated"] == 5  # 4 subject values + 1 agent about

    def test_rest_of_a_broken_about_is_not_indexed(self) -> None:
        index = build_bare_id_index(self._rdf())
        assert "118621041" not in index and "118805924" not in index

    def test_rule_counts_reach_the_record_stats(self) -> None:
        rdf = self._rdf()
        rdf["Concept"] = [{"about": "http://ddb.vocnet.org/medientyp/mt003"},
                          {"about": "http://ddb.vocnet.org/sparte/sparte005"}]
        record = {"properties": {"item-id": self._CHO}, "edm": {"RDF": rdf}}
        mc_map, ht_map, at_map, cpa, lido = _fixture_configs()
        streams, _, _, pred_info = transform_record(record, None, mc_map, ht_map, at_map, cpa, lido)
        # graph/ddbedm repairs 5 values; graph/mocho reads the same values through value_to_nt_obj too
        assert pred_info["uri_blank"]["uri_blank_r1_id_repeated"] >= 5
        assert set(pred_info["uri_blank"]) == set(URI_BLANK_RULES)
        assert "urn:ddbedm:118621041" not in "\n".join(streams["ddbedm"])



# ── Drafts 25 + 50: object → time span (cls-D64 second amendment, cls-D15 third to fifth amendments) ──

_LIDO = "http://terminology.lido-schema.org/"
_TS_OBJ = "T" * 32
_TS_CHO = "https://gemea.ise.fiz-karlsruhe.de/mocho/" + _TS_OBJ
_HAS_TS = "<https://w3id.org/mocho#hasTimeSpan>"
_TS_GRAPH = "https://test/mocho"


def _event(etype: str | list[str], *ts_ids: str) -> dict[str, Any]:
    types = [etype] if isinstance(etype, str) else etype
    ht: Any = [{"resource": _LIDO + x} for x in types]
    occ: Any = [{"resource": i} for i in ts_ids]
    return {"about": "E" + str(len(ts_ids)), "hasType": ht[0] if len(ht) == 1 else ht,
            "occuredAt": occ[0] if len(occ) == 1 else occ}


def _ts(ts_id: str, begin: Any = "1832", end: Any = "1832") -> dict[str, Any]:
    node: dict[str, Any] = {"about": ts_id}
    if begin is not None:
        node["begin"] = begin
    if end is not None:
        node["end"] = end
    return node


def _spans(rdf: dict[str, Any], sector: str = "sparte002") -> tuple[list[str], Counter[str]]:
    ctr: Counter[str] = Counter()
    return emit_object_timespans(rdf, _TS_CHO, sector, _TS_GRAPH, ctr), ctr


class TestObjectTimespansDrafts25And50:
    def test_production_span_gives_one_node_with_bounds_as_ddbedm_writes_them(self) -> None:
        values = ["1832", "1832-03-22", "1832-05", "um 1830", {"$": "Frühjahr 1832", "lang": "de"}]
        for value in values:
            rdf = {"Event": [_event("lido00007", "S1")], "TimeSpan": [_ts("S1", value, value)]}
            lines, ctr = _spans(rdf)
            node = f"_:ts_{_TS_OBJ}_0"
            assert lines[0] == f"<{_TS_CHO}> {_HAS_TS} {node} <{_TS_GRAPH}> ."
            assert f"{node} <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <http://www.europeana.eu/schemas/edm/TimeSpan>" in lines[1]
            ddbedm, _, _, _ = emit_ddbedm_triples({"TimeSpan": [_ts("S1", value, value)]}, _TS_GRAPH)
            for prop in ("begin", "end"):
                want = [l.split(" ", 2)[2] for l in ddbedm if f"/edm/{prop}>" in l]
                got = [l.split(" ", 2)[2] for l in lines if f"/edm/{prop}>" in l]
                assert got == want and len(got) == 1
            assert not any("label" in l.lower() for l in lines)
            assert ctr["nodes_written"] == 1

    def test_one_bound_only_and_no_bound(self) -> None:
        lines, _ = _spans({"Event": [_event("lido00007", "S1")], "TimeSpan": [_ts("S1", "1832", None)]})
        assert any("/edm/begin>" in l for l in lines) and not any("/edm/end>" in l for l in lines)
        lines, ctr = _spans({"Event": [_event("lido00007", "S1")], "TimeSpan": [_ts("S1", None, None)]})
        assert lines == [] and ctr["node_empty"] == 1

    def test_only_origin_events_count_and_a_type_list_qualifies(self) -> None:
        lines, _ = _spans({"Event": [_event("lido00225", "S1")], "TimeSpan": [_ts("S1")]})
        assert lines == []
        lines, _ = _spans({"Event": [_event(["lido00225", "lido00007"], "S1")], "TimeSpan": [_ts("S1")]})
        assert sum(_HAS_TS in l for l in lines) == 1
        for etype in ("lido00012", "eventType/creation", "lido00228", "eventType/publication"):
            lines, _ = _spans({"Event": [_event(etype, "S1")], "TimeSpan": [_ts("S1")]})
            assert sum(_HAS_TS in l for l in lines) == 1, etype

    def test_photography_is_a_fallback(self) -> None:
        both = {"Event": [_event("lido00007", "S1"), _event("lido01127", "S2")],
                "TimeSpan": [_ts("S1", "1832", "1832"), _ts("S2", "1900", "1900")]}
        lines, ctr = _spans(both)
        assert [l.split()[2] for l in lines if _HAS_TS in l] == [f"_:ts_{_TS_OBJ}_0"]
        assert ctr["nodes_photography"] == 0
        lines, ctr = _spans({"Event": [_event("lido01127", "S2")], "TimeSpan": [_ts("S2", "1900", "1900")]})
        assert sum(_HAS_TS in l for l in lines) == 1 and ctr["nodes_photography"] == 1
        dangling = {"Event": [_event("lido00007", "GONE"), _event("lido01127", "S2")], "TimeSpan": [_ts("S2")]}
        lines, ctr = _spans(dangling)
        assert sum(_HAS_TS in l for l in lines) == 1
        assert ctr["link_dangling_origin"] == 1 and ctr["nodes_photography"] == 1

    def test_one_node_per_time_span(self) -> None:
        rdf = {"Event": [_event("lido00007", "S1"), _event("lido00228", "S1")], "TimeSpan": [_ts("S1"), _ts("S1", "1900", "1900")]}
        lines, ctr = _spans(rdf)
        assert sum(_HAS_TS in l for l in lines) == 1 and ctr["nodes_written"] == 1
        assert any('"1832"' in l for l in lines) and not any('"1900"' in l for l in lines)

    def test_equal_bounds_in_two_records_give_two_nodes(self) -> None:
        rdf = {"Event": [_event("lido00007", "S1")], "TimeSpan": [_ts("S1")]}
        a = emit_object_timespans(rdf, _TS_CHO, "s", _TS_GRAPH, Counter())
        b = emit_object_timespans(rdf, _TS_CHO.replace("T" * 32, "U" * 32), "s", _TS_GRAPH, Counter())
        assert a[0].split()[2] != b[0].split()[2]

    def test_dangling_links(self) -> None:
        lines, ctr = _spans({"Event": [_event("lido00007", "GONE")], "TimeSpan": [_ts("S1")]})
        assert lines == []
        assert (ctr["link_dangling"], ctr["link_dangling_origin"]) == (1, 1)
        assert ctr["by_sector/sparte002/link_dangling"] == 1
        _, ctr = _spans({"Event": [_event("lido00225", "GONE")], "TimeSpan": [_ts("S1")]})
        assert (ctr["link_dangling"], ctr["link_dangling_origin"]) == (1, 0)
        literal = {"Event": [{"hasType": {"resource": _LIDO + "lido00007"}, "occuredAt": "1832"}]}
        external = {"Event": [_event("lido00007", "http://example.org/ts/1")]}
        for rdf in (literal, external):
            _, ctr = _spans(rdf)
            assert ctr["link_dangling"] == 0
        lines, ctr = _spans({"Event": [_event("lido00007", "S1", "GONE")], "TimeSpan": [_ts("S1")]})
        assert sum(_HAS_TS in l for l in lines) == 1 and ctr["link_dangling"] == 1

    def test_invalid_object_id_writes_nothing(self) -> None:
        ctr: Counter[str] = Counter()
        rdf = {"Event": [_event("lido00007", "S1")], "TimeSpan": [_ts("S1")]}
        assert emit_object_timespans(rdf, "https://gemea.ise.fiz-karlsruhe.de/mocho/short", "s", _TS_GRAPH, ctr) == []
        assert ctr["obj_id_invalid"] == 1

    def test_ddbedm_unchanged_and_labels_stable(self) -> None:
        rdf = {"Event": [_event("lido00007", "S1")], "TimeSpan": [_ts("S1")]}
        assert emit_ddbedm_triples(rdf, _TS_GRAPH)[0] == emit_ddbedm_triples(rdf, _TS_GRAPH)[0]
        first, _ = _spans(rdf)
        second, _ = _spans(rdf)
        assert first == second
        assert re.fullmatch(r"_:[A-Za-z0-9_]+", first[0].split()[2])

    def test_counts_reach_the_record_stats(self) -> None:
        rdf = {"ProvidedCHO": {"about": _DDB_ITEM + _TS_OBJ},
               "Concept": [{"about": "http://ddb.vocnet.org/medientyp/mt003"},
                           {"about": "http://ddb.vocnet.org/sparte/sparte002"}],
               "Event": [_event("lido00007", "S1"), _event("lido00225", "GONE")], "TimeSpan": [_ts("S1")]}
        mc_map, ht_map, at_map, cpa, lido = _fixture_configs()
        streams, _, _, pred_info = transform_record({"properties": {"item-id": _TS_OBJ}, "edm": {"RDF": rdf}},
                                                    None, mc_map, ht_map, at_map, cpa, lido)
        assert pred_info["timespan"]["nodes_written"] == 1 and pred_info["timespan"]["link_dangling"] == 1
        assert sum(_HAS_TS in l for l in streams["mocho"]) == 1
        nested = nest_timespan_counts(pred_info["timespan"])
        assert nested["link_dangling"] == 1
        assert [c["link_dangling"] for c in nested["by_sector"].values()] == [1]


class TestPrescanLidoDatesDraft50:
    def test_dangling_list_and_trimmed_links(self) -> None:
        from transform.constants import LIDO_CREATED
        from transform.prescan import _lido_dates
        ts_map = {"S1": {"about": "S1", "begin": "1832", "end": "1832"}}
        events = [{"hasType": {"resource": _LIDO + "lido00007"},
                   "occuredAt": [{"resource": " S1 "}, {"resource": "GONE"}, {"resource": "http://x/ts"}]}]
        ctr: Counter[str] = Counter()
        dates = _lido_dates(events, ts_map, LIDO_CREATED, "creation", ctr)
        assert len(dates) == 1 and ctr["link_dangling_origin"] == 1


# ── Draft 18 (#20): GeMeA HTTP IRIs for internal IDs in graph/mocho (Decision 31) ───────────────────────────────

from transform.constants import RDFS_LABEL
from transform.loaders import load_pt_cho_links

_M18 = "https://gemea.ise.fiz-karlsruhe.de/mocho/"
_ID18 = "A" * 32
_PROV_DERIVED18 = "<http://www.w3.org/ns/prov#wasDerivedFrom>"
_SUBJ18 = "<http://purl.org/dc/terms/subject>"


def _mocho18(rdf_extra: dict, cho_fields: dict | None = None, links: dict[str, str] | None = None,
             obj_id: str = _ID18, sector: str = _SPARTE001) -> tuple[list[str], dict]:
    """graph/mocho lines and the draft 18 counters for one record (sector 1, text)."""
    mc_map, ht_map, at_map, cpa, lido = _fixture_configs()
    rdf: dict = {"ProvidedCHO": {"about": f"http://www.deutsche-digitale-bibliothek.de/item/{obj_id}",
                                 **(cho_fields or {})}, **rdf_extra}
    lines, _, _, flags = emit_mocho_triples(
        rdf, f"{_M18}{obj_id}", f"http://www.deutsche-digitale-bibliothek.de/item/{obj_id}", sector, _MT003,
        mc_map, ht_map, at_map, cpa, lido, GRAPH_MOCHO, pt_cho_links=links,
    )
    return lines, flags["mocho_iri"]


def _derived(lines: list[str]) -> list[tuple[str, str]]:
    return [(l.split()[0], l.split()[2]) for l in lines if _PROV_DERIVED18 in l]


class TestMochoNodeIrisDraft18:
    concept, place, agent, thing, web = "C" * 32, "L" * 32, "G" * 32, "T" * 32, "W" * 32

    def test_bare_agent_id_gives_the_same_iri_in_two_records(self) -> None:
        rdf = {"Agent": {"about": self.agent, "prefLabel": {"$": "Goethe"}}}
        one, _ = _mocho18(rdf, {"contributor": {"resource": self.agent}}, obj_id="X" * 32)
        two, _ = _mocho18(rdf, {"contributor": {"resource": self.agent}}, obj_id="Y" * 32)
        iri = f"<{_M18}agent/{self.agent}>"
        assert any(iri in l for l in one) and any(iri in l for l in two)
        assert not any("urn:ddbedm:" in l and _PROV_DERIVED18 not in l for l in one + two)

    def test_bare_concept_in_subject_gets_concept_iri_and_its_label(self) -> None:
        rdf = {"Concept": {"about": self.concept, "prefLabel": {"$": "Drama", "lang": "de"}}}
        lines, ctr = _mocho18(rdf, {"dcTermsSubject": {"resource": self.concept}})
        iri = f"<{_M18}concept/{self.concept}>"
        assert any(_SUBJ18 in l and iri in l for l in lines)
        assert any(l.startswith(f'{iri} <{RDFS_LABEL}> "Drama"@de') for l in lines)
        assert ctr["minted_concept"] == 1

    def test_place_in_current_location_and_stub_share_one_iri(self) -> None:
        rdf = {"Place": {"about": self.place, "prefLabel": {"$": "Weimar"}}}
        lines, ctr = _mocho18(rdf, {"currentLocation": {"resource": self.place}})
        iri = f"<{_M18}place/{self.place}>"
        assert any("currentLocation" in l and iri in l for l in lines)
        assert sum(l.startswith(iri + f" <{RDFS_LABEL}>") for l in lines) >= 1
        assert _derived(lines) == [(iri, f"<urn:ddbedm:{self.place}>")] and ctr["minted_place"] == 1

    def test_physical_thing_parent_gets_its_iri_and_the_same_predicate(self) -> None:
        # htype_034 "File" below htype_032 "Series": RiC-O; below htype_007 "Volume": dcterms:isPartOf
        series = [{"about": self.thing, "hierarchyType": "htype_032"}]
        volume = [{"about": self.thing, "hierarchyType": "htype_007"}]
        cho = {"hierarchyType": "htype_034", "isPartOf": {"resource": self.thing}}
        rico, _ = _mocho18({"PhysicalThing": series}, cho)
        plain, _ = _mocho18({"PhysicalThing": volume}, cho)
        target = f"{_M18}physicalthing/{self.thing}"
        assert _links(rico) == [(_RICO_INCLUDED, target)]
        assert _links(plain) == [(_DCT_IS_PART_OF, target)]
        assert (f"<{target}>", f"<urn:ddbedm:{self.thing}>") in _derived(rico)

    def test_bare_part_of_that_is_no_physical_thing_stays_a_ddb_item(self) -> None:
        lines, _ = _mocho18({}, {"hierarchyType": "htype_034", "isPartOf": {"resource": "Q" * 32}})
        assert _links(lines) == [(_DCT_IS_PART_OF, "http://www.deutsche-digitale-bibliothek.de/item/" + "Q" * 32)]

    def test_http_agent_about_unchanged_then_gnd_https_and_no_provenance(self) -> None:
        gnd = "http://d-nb.info/gnd/118540238"
        rdf = {"Agent": {"about": gnd, "prefLabel": {"$": "Goethe"}}}
        lines, ctr = _mocho18(rdf, {"contributor": {"resource": gnd}})
        assert any("<https://d-nb.info/gnd/118540238>" in l for l in lines)
        assert _derived(lines) == [] and ctr["minted_agent"] == 0

    def test_each_minted_node_has_one_derivation_per_record(self) -> None:
        rdf = {"Concept": {"about": self.concept}, "Place": {"about": self.place}}
        cho = {"dcTermsSubject": [{"resource": self.concept}], "hasType": {"resource": self.concept},
               "currentLocation": {"resource": self.place}}
        lines, ctr = _mocho18(rdf, cho)
        assert sorted(_derived(lines)) == sorted([(f"<{_M18}concept/{self.concept}>", f"<urn:ddbedm:{self.concept}>"),
                                                  (f"<{_M18}place/{self.place}>", f"<urn:ddbedm:{self.place}>")])
        ddbedm, _, _, _ = emit_ddbedm_triples({"Concept": {"about": self.concept}}, GRAPH_DDBEDM)
        assert any(l.startswith(f"<urn:ddbedm:{self.concept}> ") for l in ddbedm)
        assert ctr["minted_concept"] == 1 and ctr["minted_place"] == 1

    def test_bare_web_resource_targets_are_dropped_and_http_kept(self) -> None:
        agg = {"isShownAt": {"resource": self.web}, "object": {"resource": self.web}}
        lines, ctr = _mocho18({"Aggregation": agg, "WebResource": {"about": self.web}})
        assert not any("terms/source>" in l or "foaf/0.1/thumbnail>" in l for l in lines)
        assert ctr["dropped_source"] == 1 and ctr["dropped_thumbnail"] == 1
        lines, _ = _mocho18({"Aggregation": {"isShownAt": {"resource": "https://example.org/page"},
                                             "object": {"resource": "urn:x:thumb"}}})
        assert any("terms/source> <https://example.org/page>" in l for l in lines)
        assert any("thumbnail> <urn:x:thumb>" in l for l in lines)

    def test_dangling_concept_id_minted_by_slot_class_without_provenance(self) -> None:
        lines, ctr = _mocho18({}, {"dcTermsSubject": {"resource": self.concept}})
        assert any(_SUBJ18 in l and f"<{_M18}concept/{self.concept}>" in l for l in lines)
        assert ctr["unindexed"] == 1 and _derived(lines) == []

    def test_time_span_nodes_unchanged(self) -> None:
        rdf = {"Event": [_event("lido00007", "S1")], "TimeSpan": [_ts("S1", "1832", "1832")],
               "Concept": {"about": self.concept}}
        lines, _ = _mocho18(rdf, {"dcTermsSubject": {"resource": self.concept}})
        assert sum(_HAS_TS in l for l in lines) == 1
        assert not any(l.startswith("<_:") or "timespan/" in l for l in lines)

    def test_ddbedm_stream_is_the_passthrough_of_decision_27(self) -> None:
        mc_map, ht_map, at_map, cpa, lido = _fixture_configs()
        rdf = {"ProvidedCHO": {"about": f"http://www.deutsche-digitale-bibliothek.de/item/{_ID18}",
                               "dcTermsSubject": {"resource": self.concept}},
               "Concept": {"about": self.concept}, "Place": {"about": self.place}}
        streams, *_ = transform_record({"properties": {"item-id": _ID18}, "edm": {"RDF": rdf}},
                                       None, mc_map, ht_map, at_map, cpa, lido)
        direct, _, _, _ = emit_ddbedm_triples(rdf, GRAPH_DDBEDM)
        assert streams["ddbedm"] == direct
        assert not any(_M18 + "concept/" in l or _M18 + "place/" in l for l in streams["ddbedm"])

    def test_generic_loop_mints_drops_dangling_and_no_iri_classes(self) -> None:
        rdf = {"Place": {"about": self.place}, "TimeSpan": {"about": "S" * 32}, "WebResource": {"about": self.web}}
        for value, iri in ((self.place, f"<{_M18}place/{self.place}>"), ("Z" * 32, None),
                           ("S" * 32, None), (self.web, None)):
            lines, ctr = _mocho18(rdf, {"spatial": {"resource": value}})
            hits = [l for l in lines if "spatial>" in l]
            if iri:
                assert hits and iri in hits[0]
            else:
                assert hits == []
        _, ctr = _mocho18(rdf, {"spatial": {"resource": "Z" * 32}})
        assert ctr["dropped_unindexed"] == 1
        _, ctr = _mocho18(rdf, {"spatial": {"resource": "S" * 32}})
        assert ctr["dropped_other"] == 1

    def test_one_id_of_two_classes_takes_the_first_class_and_counts(self) -> None:
        rdf = {"Concept": {"about": self.agent}, "Agent": {"about": self.agent}}
        lines, ctr = _mocho18(rdf, {"dcTermsSubject": {"resource": self.agent}})
        assert any(_SUBJ18 in l and f"<{_M18}agent/{self.agent}>" in l for l in lines)
        assert ctr["id_collision"] == 1

    def test_resource_with_http_and_bare_place(self) -> None:
        gnd = "http://d-nb.info/gnd/4065105-4"
        lines, _ = _mocho18({"Place": {"about": self.place}}, {"currentLocation": {"resource": f"{gnd} {self.place}"}})
        objs = [l.split()[2] for l in lines if "currentLocation" in l]
        assert f"<{_M18}place/{self.place}>" in objs
        assert any(o in (f"<{gnd}>", "<https://d-nb.info/gnd/4065105-4>") for o in objs)

    def test_place_with_http_about_keeps_it_and_has_no_provenance(self) -> None:
        geo = "http://www.geonames.org/2812482"
        lines, _ = _mocho18({"Place": {"about": geo, "prefLabel": {"$": "Weimar"}}})
        assert any(l.startswith(f"<{geo}> <{RDFS_LABEL}>") for l in lines)
        assert _derived(lines) == []

    def test_dangling_subject_counted_unindexed(self) -> None:
        _, ctr = _mocho18({}, {"dcTermsSubject": [{"resource": self.concept}]})
        assert ctr["unindexed"] == 1

    def test_pt_cho_table_link_writes_the_cho_iri(self) -> None:
        pt, cho = "Z22RFO5M645SDLVTS3Q6RJADEP6QYBEJ", "QR4IVRTGIVYDTHDHZLPNDTZYP2CIKOBL"
        things = [{"about": pt, "hierarchyType": "htype_032"}]
        cho_fields = {"hierarchyType": "htype_034", "isPartOf": {"resource": pt}}
        lines, ctr = _mocho18({"PhysicalThing": things}, cho_fields, links={pt: cho})
        assert _links(lines) == [(_RICO_INCLUDED, f"{_M18}{cho}")]
        assert not any("physicalthing/" in l for l in lines)
        assert (f"<{_M18}{cho}>", f"<urn:ddbedm:{pt}>") in _derived(lines)
        assert ctr["pt_cho_linked"] == 1 and ctr["minted_physicalthing"] == 1
        lines, ctr = _mocho18({"PhysicalThing": things}, cho_fields)
        assert _links(lines) == [(_RICO_INCLUDED, f"{_M18}physicalthing/{pt}")] and ctr["pt_cho_linked"] == 0

    def test_pt_cho_table_link_to_the_record_itself_is_not_a_parent_link(self) -> None:
        things = [{"about": self.thing, "hierarchyType": "htype_032"}]
        lines, ctr = _mocho18({"PhysicalThing": things}, {"hierarchyType": "htype_034", "isPartOf": {"resource": self.thing}},
                              links={self.thing: _ID18})
        assert _links(lines) == [] and ctr["pt_cho_self"] == 1
        assert not any(l.startswith(f"<{_M18}{_ID18}> {_PROV_DERIVED18}") for l in lines)


class TestLoadPtChoLinksDraft18:
    pt, cho = "Z22RFO5M645SDLVTS3Q6RJADEP6QYBEJ", "QR4IVRTGIVYDTHDHZLPNDTZYP2CIKOBL"

    def test_only_linked_rows_are_loaded(self, tmp_path: Path) -> None:
        f = tmp_path / "links table.csv"
        f.write_text(f"physicalthing_id,cho_id,status,title\n{self.pt},{self.cho},linked,Faust\n"
                     f"{'B' * 32},{'C' * 32},ambiguous,x\n", encoding="utf-8")
        assert load_pt_cho_links(f) == {self.pt: self.cho}

    @pytest.mark.parametrize("body, message", [
        ("physicalthing_id,cho_id\nX,Y\n", "missing column"),
        ("physicalthing_id,cho_id,status\nSHORT,QR4IVRTGIVYDTHDHZLPNDTZYP2CIKOBL,linked\n", "32-character"),
        ("physicalthing_id,cho_id,status\n" + "Z22RFO5M645SDLVTS3Q6RJADEP6QYBEJ,QR4IVRTGIVYDTHDHZLPNDTZYP2CIKOBL,linked\n" * 2,
         "linked twice"),
    ])
    def test_malformed_table_raises(self, tmp_path: Path, body: str, message: str) -> None:
        f = tmp_path / "links.csv"
        f.write_text(body, encoding="utf-8")
        with pytest.raises(ValueError, match=message):
            load_pt_cho_links(f)

    def test_cli_stops_before_the_first_record_on_a_missing_table(self, tmp_path: Path) -> None:
        import subprocess
        jsonl = tmp_path / "in.jsonl"
        jsonl.write_text("", encoding="utf-8")
        missing = tmp_path / "none.csv"
        run = subprocess.run([sys.executable, "-m", "transform", "--jsonl", str(jsonl), "--outdir", str(tmp_path / "out"),
                              "--pt-cho-links", str(missing)],
                             cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, check=False)
        assert run.returncode == 1
        assert "none.csv" in run.stderr
        assert not (tmp_path / "out" / "in.nq").exists()


# ── Draft 42: the $ text next to a resource stays in graph/ddbedm (gemea #50) ──

from transform.constants import DDBEDM_NS

_DC42 = "http://purl.org/dc/elements/1.1/"
_ITEM42 = "http://www.deutsche-digitale-bibliothek.de/item/"


def _ddbedm42(rdf: dict[str, Any]) -> tuple[list[str], Counter[str], Counter[str], set[str], Counter[str]]:
    """emit_ddbedm_triples with the draft 42 counter; return (lines, text_kept, unmapped, lang_coll, lang_invalid)."""
    text_kept: Counter[str] = Counter()
    unmapped: Counter[str] = Counter()
    lang_coll: set[str] = set()
    lang_invalid: Counter[str] = Counter()
    lines, _, _, _ = emit_ddbedm_triples(rdf, _DDBEDM_G, lang_coll=lang_coll, lang_invalid=lang_invalid,
                                         unmapped=unmapped, text_kept=text_kept)
    return lines, text_kept, unmapped, lang_coll, lang_invalid


def _cho42(obj_id: str, **fields: Any) -> dict[str, Any]:
    return {"ProvidedCHO": {"about": _ITEM42 + obj_id, **fields}}


def _objs42(lines: list[str], subject: str, pred: str) -> list[str]:
    """Object terms of the lines with this subject and predicate, in order."""
    head = f"<{subject}> <{pred}> "
    tail = f" <{_DDBEDM_G}> ."
    return [line[len(head):-len(tail)] for line in lines if line.startswith(head)]


class TestDdbedmValueTextDraft42:
    JKY = "JKYGBMKYVNFUGQZWRUSQMY5EALD2DFUP"
    BEET = "2AM2CRLTBCY7EGF6JIB3JK634BNKAXBQ"
    F3V = "F3VJO6QILRI2YQ3WMZQBM6HXIIXERDQE"

    def _beethoven(self) -> dict[str, Any]:
        return _cho42(
            self.BEET,
            creator=[{"resource": "http://d-nb.info/gnd/118508288", "lang": "zxx",
                      "$": "Beethoven, Ludwig van (Expression creation) (KomponistIn)"}],
            dcSubject=[{"resource": "http://d-nb.info/gnd/4052032-8", "lang": "ger", "$": "Schallplatte"},
                       {"resource": "http://d-nb.info/gnd/1668619466", "lang": "ger", "$": "Beethoven, Ludwig van"}],
            dcType={"resource": "http://d-nb.info/gnd/4244344-1", "lang": "ger", "$": "Schallplatte"},
        )

    def test_1_bare_gnd_prefix_keeps_the_name(self) -> None:
        rdf = _cho42(self.JKY, creator=[{"resource": "http://d-nb.info/gnd/", "lang": "zxx",
                                         "$": "Dress, Andreas (Herstellung) (Künstler/in)"}])
        lines, kept, *_ = _ddbedm42(rdf)
        assert _objs42(lines, _ITEM42 + self.JKY, _DC42 + "creator") == [
            "<http://d-nb.info/gnd/>", '"Dress, Andreas (Herstellung) (Künstler/in)"@zxx']
        assert kept == Counter({"ProvidedCHO.creator": 1})

    def test_2_three_keys_each_iri_plus_literal_with_its_tag(self) -> None:
        lines, kept, *_ = _ddbedm42(self._beethoven())
        subject = _ITEM42 + self.BEET
        assert _objs42(lines, subject, _DC42 + "creator") == [
            "<http://d-nb.info/gnd/118508288>", '"Beethoven, Ludwig van (Expression creation) (KomponistIn)"@zxx']
        assert _objs42(lines, subject, _DC42 + "subject") == [
            "<http://d-nb.info/gnd/4052032-8>", '"Schallplatte"@ger',
            "<http://d-nb.info/gnd/1668619466>", '"Beethoven, Ludwig van"@ger']
        assert _objs42(lines, subject, _DC42 + "type") == ["<http://d-nb.info/gnd/4244344-1>", '"Schallplatte"@ger']
        assert kept == Counter({"ProvidedCHO.creator": 1, "ProvidedCHO.dcSubject": 2, "ProvidedCHO.dcType": 1})

    def test_3_resource_broken_at_a_blank_gives_the_draft43_iri_and_the_text(self) -> None:
        text = "EntwurfTaut, BrunoArchitekt, Stadtplaner11862104170131664118621041"
        rdf = _cho42(self.F3V, dcSubject=[{"resource": "http://d-nb.info/gnd/118621041 118621041", "lang": "ger",
                                           "$": text}])
        lines, kept, *_ = _ddbedm42(rdf)
        assert _objs42(lines, _ITEM42 + self.F3V, _DC42 + "subject") == [
            "<http://d-nb.info/gnd/118621041>", f'"{text}"@ger']
        assert not any("urn:ddbedm:" in line for line in lines)
        assert kept == Counter({"ProvidedCHO.dcSubject": 1})

    @pytest.mark.parametrize("text", ["", "  ", None])
    def test_4_empty_or_blank_text_next_to_a_resource_gives_the_iri_only(self, text: Any) -> None:
        value: dict[str, Any] = {"resource": "http://d-nb.info/gnd/118540238"}
        if text is not None:
            value["$"] = text
        rdf = {"Event": {"about": "E" * 32, "P11_had_participant": value},
               "Aggregation": {"about": "G" * 32, "dataProvider": {**value, "resource": "http://ddb.example/org/1"}}}
        lines, kept, *_ = _ddbedm42(rdf)
        objs = [line.split(" ", 2)[2] for line in lines if "P11" in line or "dataProvider" in line]
        assert len(objs) == 2 and all(o.startswith("<") for o in objs)
        assert kept == Counter()

    def test_5_language_tags_as_for_a_text_only_value(self) -> None:
        for lang in ("gerger", "de-DE-x-123456789"):
            with_res, _, _, coll_res, inv_res = _ddbedm42(
                _cho42("A" * 32, dcType={"resource": "http://d-nb.info/gnd/4045895-7", "lang": lang, "$": "Foto"}))
            text_only, _, _, coll_txt, inv_txt = _ddbedm42(
                _cho42("A" * 32, dcType={"lang": lang, "$": "Foto"}))
            literal = _objs42(text_only, _ITEM42 + "A" * 32, _DC42 + "type")
            assert _objs42(with_res, _ITEM42 + "A" * 32, _DC42 + "type")[1:] == literal
            assert (coll_res, inv_res) == (coll_txt, inv_txt)
        lines, _, _, _, inv = _ddbedm42(
            _cho42("A" * 32, dcType={"resource": "http://d-nb.info/gnd/4045895-7", "lang": "gerger", "$": "Foto"}))
        assert _objs42(lines, _ITEM42 + "A" * 32, _DC42 + "type")[1] == '"Foto"@und'
        assert sum(inv.values()) >= 1

    def test_6_unmapped_key_gets_iri_and_literal(self) -> None:
        rdf = _cho42("A" * 32, fooBar={"resource": "http://example.org/x", "lang": "ger", "$": "Text"})
        lines, kept, unmapped, *_ = _ddbedm42(rdf)
        assert _objs42(lines, _ITEM42 + "A" * 32, DDBEDM_NS + "fooBar") == ["<http://example.org/x>", '"Text"@ger']
        assert unmapped == Counter({"ProvidedCHO.fooBar": 2})
        assert kept == Counter({"ProvidedCHO.fooBar": 1})

    def test_7_two_uris_and_text_give_two_iris_one_literal(self) -> None:
        rdf = _cho42("A" * 32, spatial={"resource": "http://d-nb.info/gnd/4044283-4 https://www.geonames.org/2855745",
                                        "$": "Paderborn"})
        lines, *_ = _ddbedm42(rdf)
        assert _objs42(lines, _ITEM42 + "A" * 32, "http://purl.org/dc/terms/spatial") == [
            "<http://d-nb.info/gnd/4044283-4>", "<https://www.geonames.org/2855745>", '"Paderborn"']

    def test_8_resource_of_blanks_gives_the_literal_only(self) -> None:
        lines, kept, *_ = _ddbedm42(_cho42("A" * 32, format={"resource": "   ", "$": "1 Bd."}))
        assert _objs42(lines, _ITEM42 + "A" * 32, _DC42 + "format") == ['"1 Bd."']
        assert kept == Counter({"ProvidedCHO.format": 1})

    def test_9_bare_id_resource_is_expanded_and_keeps_the_text(self) -> None:
        agent = "B" * 32
        rdf = {**_cho42("A" * 32, creator={"resource": agent, "$": "Goethe (Autor)"}),
               "Agent": {"about": agent, "prefLabel": "Goethe"}}
        lines, *_ = _ddbedm42(rdf)
        assert _objs42(lines, _ITEM42 + "A" * 32, _DC42 + "creator") == [f"<urn:ddbedm:{agent}>", '"Goethe (Autor)"']

    def test_10_default_off_and_other_graphs_unchanged(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from transform import emitters
        from transform.utils import value_to_nt_obj
        value = {"resource": "http://d-nb.info/gnd/118508288", "$": "Beethoven", "lang": "zxx"}
        assert value_to_nt_obj(value) == ["<http://d-nb.info/gnd/118508288>"]
        assert value_to_nt_obj([value]) == ["<http://d-nb.info/gnd/118508288>"]
        configs = _fixture_configs()
        records = [{"properties": {"item-id": oid}, "edm": {"RDF": {
                        **rdf, "Concept": [{"about": "http://ddb.vocnet.org/sparte/sparte002"},
                                           {"about": "http://ddb.vocnet.org/medientyp/mt003"}]}}}
                   for oid, rdf in ((self.BEET, self._beethoven()),
                                    (self.JKY, _cho42(self.JKY, creator=[{"resource": "http://d-nb.info/gnd/",
                                                                          "lang": "zxx", "$": "Dress, Andreas"}])))]
        now = [transform_record(r, None, *configs)[0] for r in records]

        def without_text(*args: Any, **kwargs: Any) -> list[str]:
            kwargs["keep_text"] = False
            return value_to_nt_obj(*args, **kwargs)

        monkeypatch.setattr(emitters, "value_to_nt_obj", without_text)
        before = [transform_record(r, None, *configs)[0] for r in records]
        for after, old in zip(now, before):
            assert after["mocho"] == old["mocho"]
            assert after["prov"] == old["prov"]
            assert len(after["ddbedm"]) > len(old["ddbedm"])
            assert [line for line in after["ddbedm"] if line in old["ddbedm"]] == old["ddbedm"]

    def test_11_counter_reaches_the_run_stats_and_the_merges(self, tmp_path: Path) -> None:
        import json as _json42
        import subprocess

        from transform import merge
        from transform.tools import merge_stats
        rec = {"properties": {"item-id": self.BEET}, "edm": {"RDF": self._beethoven()}}
        jsonl = tmp_path / "in.jsonl"
        jsonl.write_text(_json42.dumps(rec) + "\n", encoding="utf-8")
        run = subprocess.run([sys.executable, "-m", "transform", "--jsonl", str(jsonl), "--outdir", str(tmp_path)],
                             cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, check=False)
        assert run.returncode == 0, run.stderr
        stats_path = tmp_path / "in-stats.json"
        want = {"ProvidedCHO.dcSubject": 2, "ProvidedCHO.creator": 1, "ProvidedCHO.dcType": 1}
        assert _json42.loads(stats_path.read_text(encoding="utf-8"))["ddbedm_text_with_resource"] == want
        old = tmp_path / "old-stats.json"
        old.write_text(_json42.dumps({"records": {"processed": 1}}), encoding="utf-8")
        doubled = {k: 2 * v for k, v in want.items()}
        assert merge._merge_stats([stats_path, stats_path, old])["ddbedm_text_with_resource"] == doubled
        assert merge_stats.merge([stats_path, stats_path, old])["ddbedm_text_with_resource"] == doubled

    def test_12_non_string_text(self) -> None:
        five, kept5, *_ = _ddbedm42(_cho42("A" * 32, dcType={"resource": "http://x.example/t", "$": 5}))
        zero, kept0, *_ = _ddbedm42(_cho42("A" * 32, dcType={"resource": "http://x.example/t", "$": 0}))
        assert _objs42(five, _ITEM42 + "A" * 32, _DC42 + "type") == ["<http://x.example/t>", '"5"']
        assert _objs42(zero, _ITEM42 + "A" * 32, _DC42 + "type") == ["<http://x.example/t>"]
        assert (sum(kept5.values()), sum(kept0.values())) == (1, 0)

    def test_13_fixtures_with_resource_and_text_gain_only_the_literal(self) -> None:
        expected = {"bare_id": ('<http://purl.org/dc/elements/1.1/subject> "Goethe, Johann Wolfgang von"@ger'),
                    "multi_uri": ('<http://purl.org/dc/elements/1.1/type> "Streetart"@ger')}
        for name, part in expected.items():
            ddbedm = [line for line in _run_fixture(name) if line.endswith(f"<{GRAPH_DDBEDM}> .")]
            assert sum(part in line for line in ddbedm) == 1



# ─── draft 08: record-scoped Event IRIs in graph/ddbedm (gemea #12) ─────────────────────────────────────────
_EDM08 = "http://www.europeana.eu/schemas/edm/"
_P11_08 = "http://www.cidoc-crm.org/cidoc-crm/P11_had_participant"
_ITEM08 = "http://www.deutsche-digitale-bibliothek.de/item/"
_OBJ08 = "O" * 32
_EV08 = "E" * 32
_SCOPED08 = f"urn:ddbedm:{_OBJ08}:{_EV08}"
_EXAMPLES08 = ("222KXXCP35YRN6YVYB7R3A34IZBPKJFF", "2222TN7XOTF7AB6YC7NIN267JBP7YB57",
               "37RSDAW2XVZTTD75PKFDOFMHS6UH4LHD", "CDF746PPINIOJUN6456UW67QE6YKNGM7")


def _rdf08(obj_id: str = _OBJ08, event_about: str = _EV08, **extra: Any) -> dict[str, Any]:
    """A record with one CHO (hasMet → the event) and one Event of the given about."""
    rdf: dict[str, Any] = {
        "ProvidedCHO": {"about": _ITEM08 + obj_id, "hasMet": {"resource": event_about, "$": ""}},
        "Event": {"about": event_about,
                  "hasType": {"resource": "http://terminology.lido-schema.org/eventType/publication", "$": ""}},
    }
    rdf.update(extra)
    return rdf


def _ddbedm08(rdf: dict[str, Any], emitted: dict[str, str] | None = None, **kw: Any) -> list[str]:
    lines, *_ = emit_ddbedm_triples(rdf, _DDBEDM_G, emitted=emitted, **kw)
    return lines


def _subjects08(lines: list[str], edm_class: str = "Event") -> list[str]:
    """Subjects of the rdf:type <edm_class> lines, in order."""
    tail = f"> <{RDF_TYPE}> <{_EDM08}{edm_class}> <{_DDBEDM_G}> ."
    return [line[1:-len(tail)] for line in lines if line.endswith(tail)]


def _example08(obj_id: str) -> dict[str, Any]:
    with open(_FIXTURES / f"event08_{obj_id}.json", encoding="utf-8") as f:
        return dict(_json.load(f))


class TestEventScopedIriDraft08:
    def test_1_mint_bare_id_event_scoped(self) -> None:
        assert mint_bare_id("Event", _EV08, obj_id=_OBJ08) == _SCOPED08
        assert mint_bare_id("Event", _EV08) == f"urn:ddbedm:{_EV08}"

    @pytest.mark.parametrize("cls", ["Agent", "Place", "TimeSpan", "Concept"])
    def test_2_other_classes_unscoped(self, cls: str) -> None:
        assert mint_bare_id(cls, _EV08, obj_id=_OBJ08) == f"urn:ddbedm:{_EV08}"

    def test_2_cho_is_the_ddb_item(self) -> None:
        assert mint_bare_id("ProvidedCHO", _EV08, obj_id=_OBJ08) == _ITEM08 + _EV08

    def test_3_event_subject_scoped(self) -> None:
        lines = _ddbedm08(_rdf08())
        assert _subjects08(lines) == [_SCOPED08]
        assert not any(f"<urn:ddbedm:{_EV08}>" in line for line in lines)

    def test_4_hasmet_link_scoped(self) -> None:
        lines = _ddbedm08(_rdf08())
        assert f"<{_ITEM08}{_OBJ08}> <{_EDM08}hasMet> <{_SCOPED08}> <{_DDBEDM_G}> ." in lines

    @pytest.mark.parametrize("agent_about", ["A" * 32, "http://d-nb.info/gnd/118713507"])
    def test_5_was_present_at_link_scoped(self, agent_about: str) -> None:
        rdf = _rdf08(Agent={"about": agent_about, "wasPresentAt": {"resource": _EV08, "$": ""}})
        lines = _ddbedm08(rdf)
        agent = mint_bare_id("Agent", agent_about)
        assert f"<{agent}> <{_EDM08}wasPresentAt> <{_SCOPED08}> <{_DDBEDM_G}> ." in lines

    def test_6_two_records_same_event_id_two_nodes(self) -> None:
        emitted: dict[str, str] = {}
        first = _ddbedm08(_rdf08("O" * 32), emitted)
        second = _ddbedm08(_rdf08("P" * 32), emitted)
        assert _subjects08(first) == [f"urn:ddbedm:{'O' * 32}:{_EV08}"]
        assert _subjects08(second) == [f"urn:ddbedm:{'P' * 32}:{_EV08}"]
        events_first = {line for line in first if line.startswith("<urn:ddbedm:")}
        events_second = {line for line in second if line.startswith("<urn:ddbedm:")}
        assert events_first and events_second and not events_first & events_second

    def test_7_http_event_about_unchanged(self) -> None:
        about = "http://deutsche-digitale-bibliothek.de/edm/event/X1"
        lines = _ddbedm08(_rdf08(event_about=about))
        assert _subjects08(lines) == [about]
        assert f"<{_ITEM08}{_OBJ08}> <{_EDM08}hasMet> <{about}> <{_DDBEDM_G}> ." in lines

    def test_8_token_and_pointer_abouts_scoped(self) -> None:
        lines = _ddbedm08(_rdf08(event_about="event/creation"))
        scoped = f"urn:ddbedm:{_OBJ08}:event/creation"
        assert _subjects08(lines) == [scoped]
        assert f"<{_ITEM08}{_OBJ08}> <{_EDM08}hasMet> <{scoped}> <{_DDBEDM_G}> ." in lines
        assert mint_bare_id("Event", "#/event/Herstellung%201", obj_id=_OBJ08) == \
            f"urn:ddbedm:{_OBJ08}:#/event/Herstellung%201"
        index = build_bare_id_index({"Event": {"about": "#/event/Herstellung-1"}}, obj_id=_OBJ08)
        assert index == {"#/event/Herstellung-1": f"urn:ddbedm:{_OBJ08}:#/event/Herstellung-1"}

    def test_9_dangling_event_token_unchanged(self) -> None:
        rdf = {"ProvidedCHO": {"about": _ITEM08 + _OBJ08, "hasMet": {"resource": "#/event/Herstellung-1", "$": ""}}}
        lines = _ddbedm08(rdf)
        assert f"<{_ITEM08}{_OBJ08}> <{_EDM08}hasMet> <#/event/Herstellung-1> <{_DDBEDM_G}> ." in lines

    @pytest.mark.parametrize("cho_about", [_ITEM08 + _OBJ08, _OBJ08])
    def test_10_obj_id_from_cho_about(self, cho_about: str) -> None:
        rdf = _rdf08()
        rdf["ProvidedCHO"]["about"] = cho_about
        assert _subjects08(_ddbedm08(rdf)) == [_SCOPED08]

    def test_10_no_cho_unscoped(self) -> None:
        rdf = _rdf08()
        del rdf["ProvidedCHO"]
        assert _subjects08(_ddbedm08(rdf)) == [f"urn:ddbedm:{_EV08}"]

    def test_10_explicit_obj_id_wins(self) -> None:
        assert _subjects08(_ddbedm08(_rdf08(), obj_id="Q" * 32)) == [f"urn:ddbedm:{'Q' * 32}:{_EV08}"]

    def test_11_transform_record_scopes_events(self) -> None:
        mc, ht, at, cpa, lido = _fixture_configs()  # type: ignore[no-untyped-call]
        rec = _example08(_EXAMPLES08[0])
        streams, *_ = transform_record(rec, None, mc, ht, at, cpa, lido)
        assert _subjects08(_ddbedm08_graph(streams["ddbedm"])) == \
            [f"urn:ddbedm:{_EXAMPLES08[0]}:TXOBF6SB26VQ4CP5HZ6VTDUJFBW2SH3V"]

    def test_12_shared_agent_was_present_at_first_record(self) -> None:
        gnd = "http://d-nb.info/gnd/118713507"
        def rec(obj_id: str) -> dict[str, Any]:
            rdf = _rdf08(obj_id, Agent={"about": gnd, "wasPresentAt": {"resource": _EV08, "$": ""}})
            rdf["Event"]["P11_had_participant"] = {"resource": gnd, "$": ""}
            return rdf
        emitted: dict[str, str] = {}
        lines = _ddbedm08(rec("O" * 32), emitted) + _ddbedm08(rec("P" * 32), emitted)
        present = [line for line in lines if f"<{_EDM08}wasPresentAt>" in line]
        assert present == [f"<{gnd}> <{_EDM08}wasPresentAt> <urn:ddbedm:{'O' * 32}:{_EV08}> <{_DDBEDM_G}> ."]
        for obj_id in ("O" * 32, "P" * 32):
            assert f"<urn:ddbedm:{obj_id}:{_EV08}> <{_P11_08}> <{gnd}> <{_DDBEDM_G}> ." in lines

    def test_13_timespan_matching_unchanged(self) -> None:
        rdf = _example08(_EXAMPLES08[0])["edm"]["RDF"]
        cho = "https://gemea.ise.fiz-karlsruhe.de/mocho/" + _EXAMPLES08[0]
        plain = emit_object_timespans(rdf, cho, "s", _TS_GRAPH, Counter())
        scoped = emit_object_timespans(rdf, cho, "s", _TS_GRAPH, Counter(),
                                       bare_id_to_uri=build_bare_id_index(rdf, obj_id=_EXAMPLES08[0]))
        assert scoped == plain

    def test_14_event_wins_over_other_class(self) -> None:
        rdf = {"Event": {"about": _EV08}, "Agent": {"about": _EV08}}
        assert build_bare_id_index(rdf, obj_id=_OBJ08) == {_EV08: _SCOPED08}
        rdf_rev = {"Agent": {"about": _EV08}, "Event": {"about": _EV08}}
        assert build_bare_id_index(rdf_rev, obj_id=_OBJ08) == {_EV08: _SCOPED08}
        lines = _ddbedm08(_rdf08(Agent={"about": _EV08}))
        assert f"<{_ITEM08}{_OBJ08}> <{_EDM08}hasMet> <{_SCOPED08}> <{_DDBEDM_G}> ." in lines

    def test_15_multi_part_event_about(self) -> None:
        second = "F" * 32
        lines = _ddbedm08(_rdf08(event_about=f"{_EV08} {second}"))
        assert _subjects08(lines) == [_SCOPED08]
        assert f"<{_SCOPED08}> <{OWL_SAMEAS}> <{second}> <{_DDBEDM_G}> ." in lines
        index = build_bare_id_index(_rdf08(event_about=f"{_EV08} {second}"), obj_id=_OBJ08)
        assert index[_EV08] == _SCOPED08
        assert index[second] == f"urn:ddbedm:{_OBJ08}:{second}"

    @pytest.mark.parametrize("about", [_ITEM08 + _OBJ08, _ITEM08 + _OBJ08 + "/", _OBJ08,
                                       "http://example.org/" + _OBJ08])
    def test_16_object_id_from_rdf(self, about: str) -> None:
        assert object_id_from_rdf({"ProvidedCHO": {"about": about}}) == _OBJ08

    def test_16_list_cho_takes_the_first(self) -> None:
        rdf = {"ProvidedCHO": [{"about": _ITEM08 + _OBJ08}, {"about": _ITEM08 + "P" * 32}]}
        assert object_id_from_rdf(rdf) == _OBJ08
        assert get_object_id({"edm": {"RDF": rdf}}) is None   # transform_record still rejects a list CHO

    @pytest.mark.parametrize("rdf", [{}, {"ProvidedCHO": {}}, {"ProvidedCHO": []}, {"ProvidedCHO": {"about": "short"}},
                                     {"ProvidedCHO": {"about": 7}}, None])
    def test_16_no_object_id(self, rdf: Any) -> None:
        assert object_id_from_rdf(rdf) is None

    def test_18_examples_one_node_per_record(self) -> None:
        emitted: dict[str, str] = {}
        per_record = {obj_id: _ddbedm08(_example08(obj_id)["edm"]["RDF"], emitted) for obj_id in _EXAMPLES08}
        happened = {}
        for obj_id, lines in per_record.items():
            subjects = _subjects08(lines)
            assert subjects and all(s.startswith(f"urn:ddbedm:{obj_id}:") for s in subjects)
            assert len(subjects) == len(set(subjects))
            happened[obj_id] = {line.split()[2] for line in lines if f"<{_EDM08}happenedAt>" in line}
        assert happened["222KXXCP35YRN6YVYB7R3A34IZBPKJFF"] == {"<urn:ddbedm:SGUMWFCAPJGA4VAG5H5O4IZEF7MFXMKD>"}
        assert len(happened["2222TN7XOTF7AB6YC7NIN267JBP7YB57"]) == 1
        assert happened["2222TN7XOTF7AB6YC7NIN267JBP7YB57"] != happened["222KXXCP35YRN6YVYB7R3A34IZBPKJFF"]
        all_subjects = [s for lines in per_record.values() for s in _subjects08(lines)]
        assert len(all_subjects) == len(set(all_subjects)) == 6


def _ddbedm08_graph(lines: list[str]) -> list[str]:
    """transform_record writes the real graph IRI; rewrite it to the test graph for _subjects08."""
    return [line.replace(f"<{GRAPH_DDBEDM}> .", f"<{_DDBEDM_G}> .") for line in lines]


# ── draft 33: speech subject overrides mo:MusicalManifestation (cls-D37, gemea #36) ──────────────────

_ACO_AUDIO = "https://w3id.org/ac-ontology/aco#AudioManifestation"
_MO_MANI   = "http://purl.org/ontology/mo/MusicalManifestation"
_SPARTE005_33 = "http://ddb.vocnet.org/sparte/sparte005"
_ID_SPEECH_33 = "2PEVEVWFMEN4YI3NKB2734MAOH553SCN"   # Schellackplatte, subject "Sprechplatte & … & Predigt"
_ID_OPER_33   = "222OD35DLQ2OWKMV3XY3V7IATFPCHAVU"   # Schellackplatte, subject "Oper" (control)
_SPEECH_TERMS_33 = ("Sprechplatte", "Rede", "Predigt", "Lesung", "Hörspiel", "Rezitation", "Sprachaufnahme")


def _audio_fixture33(obj_id: str) -> dict[str, Any]:
    import json as _json33
    path = Path(__file__).parent / "fixtures" / f"audio_{obj_id}.json"
    with open(path, encoding="utf-8") as fh:
        record: dict[str, Any] = _json33.load(fh)
    return record


def _retype33(configs: tuple[dict[Any, Any], dict[Any, Any]], sector: str, dctypes: list[str],
              speech: bool) -> tuple[set[str], str, str, dict[str, Any]]:
    mc_map, ht_map = configs
    audio_map = load_audio_type2class(_CONFIG / "audio_type2class.json")
    lines, target_class, wemi, flags = retype_entities(
        sector, _MT001, None, [{"$": t} for t in dctypes],
        "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "S" * 32 + ">", mc_map, ht_map, audio_map, GRAPH_MOCHO,
        speech_subject=speech,
    )
    return _rdf_types(lines), target_class, wemi, flags


def _mocho_types33(record: dict[str, Any], speech_terms: tuple[str, ...]) -> tuple[list[str], dict[str, Any]]:
    mc, ht, at, cpa, lido = _fixture_configs()  # type: ignore[no-untyped-call]
    streams, _werk, dispatch, _pred = transform_record(record, None, mc, ht, at, cpa, lido,
                                                       speech_terms=speech_terms)
    return streams["mocho"], dispatch


class TestSpeechSubjectOverride:
    """Draft 33 rules A2 and A5: a speech subject types a group-A record aco:AudioManifestation."""

    def test_speech_subject_overrides_group_a(self, configs: tuple[dict[Any, Any], dict[Any, Any]]) -> None:
        types, target_class, wemi, flags = _retype33(configs, _SPARTE005_33, ["Schellackplatte"], True)
        assert _ACO_AUDIO in types
        assert _MO_MANI not in types
        assert target_class == _ACO_AUDIO
        assert wemi == "M"
        assert flags["audio_speech_override"] == 1

    def test_group_a_without_speech_stays_musical(self, configs: tuple[dict[Any, Any], dict[Any, Any]]) -> None:
        types, target_class, _, flags = _retype33(configs, _SPARTE005_33, ["Schellackplatte"], False)
        assert _MO_MANI in types
        assert _ACO_AUDIO not in types
        assert target_class == _MO_MANI
        assert flags["audio_speech_override"] == 0

    def test_group_b_with_speech_unchanged(self, configs: tuple[dict[Any, Any], dict[Any, Any]]) -> None:
        types, target_class, _, flags = _retype33(configs, _SPARTE005_33, ["Hörfunksendung"], True)
        assert types == _retype33(configs, _SPARTE005_33, ["Hörfunksendung"], False)[0]
        assert _ACO_AUDIO in types
        assert target_class == _ACO_AUDIO
        assert flags["audio_speech_override"] == 0

    def test_htype_sector_unchanged(self, configs: tuple[dict[Any, Any], dict[Any, Any]]) -> None:
        """Sector 1 mt001 is htype first: no audio dispatch, so the speech flag changes nothing."""
        mc_map, ht_map = configs
        audio_map = load_audio_type2class(_CONFIG / "audio_type2class.json")
        args = (_SPARTE001, _MT001, "htype_007", [{"$": "Schellackplatte"}],
                "<urn:x>", mc_map, ht_map, audio_map, GRAPH_MOCHO)
        with_speech = retype_entities(*args, speech_subject=True)
        without = retype_entities(*args)
        assert with_speech[:3] == without[:3]
        assert with_speech[3]["audio_speech_override"] == 0

    def test_group_a_after_non_a_dctype(self, configs: tuple[dict[Any, Any], dict[Any, Any]]) -> None:
        """A later group-A dc:type still triggers the dispatch, and the override applies to it."""
        types, _, _, flags = _retype33(configs, _SPARTE005_33, ["Hörfunksendung", "Schellackplatte"], True)
        assert _ACO_AUDIO in types and _MO_MANI not in types
        assert flags["audio_speech_override"] == 1
        types, _, _, flags = _retype33(configs, _SPARTE005_33, ["Hörfunksendung", "Schellackplatte"], False)
        assert _MO_MANI in types and _ACO_AUDIO not in types
        assert flags["audio_speech_override"] == 0


class TestSpeechSubjectText:
    """Draft 33 rules A3 and A4: subject text and whole-word matching."""

    def test_subject_texts_shapes(self) -> None:
        from transform.emitters import subject_texts
        concepts: dict[str, dict[str, Any]] = {
            "V4UG": {"about": "V4UG", "prefLabel": [{"$": "Sprechplatte & Predigt"}, "Rede"]}}
        vals: list[Any] = [
            {"$": "Sprechplatte & Rezitation & Lyrik"},          # dcSubject literal
            {"resource": "V4UG", "$": ""},                       # internal ID → Concept prefLabels
            {"resource": "http://d-nb.info/gnd/4270582-4", "$": "Sprechplatte"},   # GND IRI with $
            {"resource": "http://d-nb.info/gnd/4043582-9", "$": ""},               # GND IRI, no $, no Concept
            "Lesung",                                            # plain string
        ]
        assert subject_texts(vals, concepts) == [
            "Sprechplatte & Rezitation & Lyrik", "Sprechplatte & Predigt", "Rede", "Sprechplatte", "Lesung",
        ]

    @pytest.mark.parametrize("text, expected", [
        ("Sprechplatte & Sprachstudie & Sorbisch & Predigt", True),
        ("Predigten", False),
        ("Rederecht", False),
        ("Oper", False),
        ("REZITATION", True),
        ("Hörspiel", True),
        ("Hörspiel", True),       # decomposed (NFD)
        ("Ohörspiel", False),          # letter before the term
        ("Hörspiele", False),
        ("Lied & Sprechplatte & Rezitation & Drama", True),
    ])
    def test_has_speech_term_whole_word(self, text: str, expected: bool) -> None:
        from transform.emitters import has_speech_term
        assert has_speech_term([text], _SPEECH_TERMS_33) is expected

    def test_has_speech_term_decomposed_term(self) -> None:
        from transform.emitters import has_speech_term
        assert has_speech_term(["Hörspiel"], ("Hörspiel",)) is True

    def test_no_terms_no_match(self) -> None:
        from transform.emitters import has_speech_term
        assert has_speech_term(["Sprechplatte"], ()) is False


class TestLoadSpeechSubjectTerms:
    """Draft 33 rule A1 and code §B: the speech_subject_terms loader."""

    def _write(self, tmp_path: Path, value: Any) -> Path:
        import json as _json33
        path = tmp_path / "audio.json"
        path.write_text(_json33.dumps({"_doc": {}, "speech_subject_terms": value}), encoding="utf-8")
        return path

    def test_real_config_has_the_seven_terms(self) -> None:
        from transform.loaders import load_speech_subject_terms
        assert load_speech_subject_terms(_CONFIG / "audio_type2class.json") == _SPEECH_TERMS_33

    def test_missing_key_gives_empty(self, tmp_path: Path) -> None:
        import json as _json33

        from transform.loaders import load_speech_subject_terms
        path = tmp_path / "audio.json"
        path.write_text(_json33.dumps({"_doc": {}}), encoding="utf-8")
        assert load_speech_subject_terms(path) == ()

    def test_terms_are_nfc(self, tmp_path: Path) -> None:
        from transform.loaders import load_speech_subject_terms
        assert load_speech_subject_terms(self._write(tmp_path, ["Hörspiel"])) == ("Hörspiel",)

    @pytest.mark.parametrize("value", [
        "Sprechplatte", ["Sprechplatte", 3], [""], ["   "], ["Predigt", "predigt"],
    ])
    def test_bad_values_raise(self, tmp_path: Path, value: Any) -> None:
        from transform.loaders import load_speech_subject_terms
        with pytest.raises(ValueError):
            load_speech_subject_terms(self._write(tmp_path, value))

    def test_load_audio_type2class_ignores_speech_key(self, tmp_path: Path) -> None:
        import json as _json33
        raw = _json33.loads((_CONFIG / "audio_type2class.json").read_text(encoding="utf-8"))
        without = dict(raw)
        without.pop("speech_subject_terms")
        path = tmp_path / "audio.json"
        path.write_text(_json33.dumps(without), encoding="utf-8")
        assert load_audio_type2class(_CONFIG / "audio_type2class.json") == load_audio_type2class(path)


class TestSpeechOverrideRecords:
    """Draft 33 tests 9, 10, 12, 13: saved records through transform_record and the CLI."""

    def test_speech_record_becomes_audio(self) -> None:
        from transform.loaders import load_speech_subject_terms
        terms = load_speech_subject_terms(_CONFIG / "audio_type2class.json")
        lines, dispatch = _mocho_types33(_audio_fixture33(_ID_SPEECH_33), terms)
        types = _rdf_types(lines)
        assert _ACO_AUDIO in types and _MO_MANI not in types
        assert dispatch["target_class"] == _ACO_AUDIO
        assert dispatch["audio_speech_override"] == 1

    def test_override_changes_only_the_type_line(self) -> None:
        """graph/mocho differs only in the rdf:type line; ddbedm and prov are unchanged (rule A7)."""
        mc, ht, at, cpa, lido = _fixture_configs()  # type: ignore[no-untyped-call]
        record = _audio_fixture33(_ID_SPEECH_33)
        before, _, _, _ = transform_record(record, None, mc, ht, at, cpa, lido)
        after, _, _, _ = transform_record(record, None, mc, ht, at, cpa, lido, speech_terms=_SPEECH_TERMS_33)
        assert before["ddbedm"] == after["ddbedm"]
        assert before["prov"] == after["prov"]
        removed = sorted(set(before["mocho"]) - set(after["mocho"]))
        added = sorted(set(after["mocho"]) - set(before["mocho"]))
        assert len(removed) == len(added) == 1
        assert f"<{_MO_MANI}>" in removed[0] and f"<{_ACO_AUDIO}>" in added[0]

    def test_control_record_unchanged(self) -> None:
        record = _audio_fixture33(_ID_OPER_33)
        mc, ht, at, cpa, lido = _fixture_configs()  # type: ignore[no-untyped-call]
        before = transform_record(record, None, mc, ht, at, cpa, lido)[0]
        after, _, dispatch, _ = transform_record(record, None, mc, ht, at, cpa, lido,
                                                 speech_terms=_SPEECH_TERMS_33)
        assert before == after
        assert _MO_MANI in _rdf_types(after["mocho"])
        assert dispatch["audio_speech_override"] == 0

    def test_mocho_no_subjects_unchanged(self) -> None:
        record = _audio_fixture33(_ID_SPEECH_33)
        cho = record["edm"]["RDF"]["ProvidedCHO"]
        for key in ("dcSubject", "dcTermsSubject", "dcTermSubject"):
            cho.pop(key, None)
        lines, dispatch = _mocho_types33(record, _SPEECH_TERMS_33)
        assert _MO_MANI in _rdf_types(lines)
        assert dispatch["audio_speech_override"] == 0

    def test_speech_flag_reaches_run_stats(self, tmp_path: Path) -> None:
        """The CLI loads the terms from --audio and writes dispatch.audio_speech_override."""
        import json as _json33
        import subprocess
        jsonl = tmp_path / "in.jsonl"
        jsonl.write_text("\n".join(_json33.dumps(_audio_fixture33(i)) for i in (_ID_SPEECH_33, _ID_OPER_33))
                         + "\n", encoding="utf-8")
        run = subprocess.run([sys.executable, "-m", "transform", "--jsonl", str(jsonl), "--outdir", str(tmp_path),
                              "--stats", "dispatch"],
                             cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, check=False)
        assert run.returncode == 0, run.stderr
        stats = _json33.loads((tmp_path / "in-stats.json").read_text(encoding="utf-8"))
        assert stats["dispatch"]["audio_speech_override"] == 1
        assert stats["dispatch"]["manifestation_classes"].get(_to_curie33(_ACO_AUDIO), 0) >= 1

    def test_make_fixtures_style_call_overrides(self) -> None:
        """A caller that loads its configs as make_fixtures does gets the override (no silent default)."""
        from transform.loaders import (
            load_class_prop_alignment,
            load_lido_event_types,
            load_speech_subject_terms,
        )
        mc = load_mediatype_class(_CONFIG / "lookup_mediatype_class.csv")
        ht = load_htype_map(_CONFIG / "lookup_htype_doco_rico.csv")
        at = load_audio_type2class(_CONFIG / "audio_type2class.json")
        speech = load_speech_subject_terms(_CONFIG / "audio_type2class.json")
        cpa = load_class_prop_alignment(_CONFIG / "lookup_class_prop_alignment.csv")
        lido = load_lido_event_types(_CONFIG / "lido_event_types.csv")
        streams, _, _, _ = transform_record(_audio_fixture33(_ID_SPEECH_33), None, mc, ht, at, cpa, lido,
                                            speech_terms=speech)
        assert _ACO_AUDIO in _rdf_types(streams["mocho"])

    @pytest.mark.parametrize("rel_path", [
        "scripts/transform/__main__.py",
        "scripts/transform/tests/make_fixtures.py",
        "scripts/transform/tests/test_view_fields.py",
        "quality/shacl/validate_records.py",
    ])
    def test_production_callers_pass_speech_terms(self, rel_path: str) -> None:
        """Every non-unit-test caller of transform_record passes speech_terms."""
        import ast
        root = Path(__file__).resolve().parents[3]
        tree = ast.parse((root / rel_path).read_text(encoding="utf-8"))
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
                 and ((isinstance(n.func, ast.Name) and n.func.id == "transform_record")
                      or (isinstance(n.func, ast.Subscript) and "transform_record" in ast.dump(n.func)))]
        assert calls, f"no transform_record call found in {rel_path}"
        for call in calls:
            assert any(kw.arg == "speech_terms" for kw in call.keywords), f"{rel_path}:{call.lineno}"


def _to_curie33(iri: str) -> str:
    from transform.utils import _to_curie
    return _to_curie(iri)


# ── werk_staging dc_date and dc_issued (Werk linking) ───────────────────────

_WS_CHO_URI = "https://gemea.ise.fiz-karlsruhe.de/mocho/" + "W" * 32
_WS_CLS = "http://rdaregistry.info/Elements/c/C10007"
_WS_OLD_COLUMNS = (
    "ddb_obj_id VARCHAR PRIMARY KEY, cho_uri VARCHAR, target_class VARCHAR, dc_title VARCHAR, "
    "dc_alternative VARCHAR[], dc_created VARCHAR, creator_uris VARCHAR[], creator_literals VARCHAR[], "
    "type_group VARCHAR, gnd_classes VARCHAR[], sector INTEGER, htype VARCHAR, has_type VARCHAR[], "
    "has_type_label VARCHAR[]"
)


def _ws_row(**fields: Any) -> dict[str, Any]:
    row = werk_staging_row(_WS_CHO_URI, {"hierarchyType": "htype_021", "title": {"$": "Faust"}, **fields}, _WS_CLS)
    assert row is not None
    return row


def _ws_record(**fields: Any) -> dict[str, Any]:
    return {"properties": {"item-id": "U" * 32}, "edm": {"RDF": {
        "ProvidedCHO": {"about": "http://www.deutsche-digitale-bibliothek.de/item/" + "U" * 32,
                        "hierarchyType": "htype_021", "title": {"$": "Faust"}, **fields},
        "Concept": [{"about": "http://ddb.vocnet.org/sparte/sparte002"},
                    {"about": "http://ddb.vocnet.org/medientyp/mt003"}]}}}


def _ws_cli(tmp_path: Path, record: dict[str, Any]) -> Any:
    import json as _json_ws2
    import subprocess
    jsonl = tmp_path / "in.jsonl"
    jsonl.write_text(_json_ws2.dumps(record) + "\n", encoding="utf-8")
    return subprocess.run([sys.executable, "-m", "transform", "--jsonl", str(jsonl), "--outdir", str(tmp_path)],
                          cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, check=False)


class TestWerkStagingDates:
    """dc_date and dc_issued: every text as delivered, in order; dc_created unchanged."""

    def test_issued_values_in_order(self) -> None:
        row = _ws_row(issued=["1808", "1808 [erschienen 1809]"])
        assert row["dc_issued"] == ["1808", "1808 [erschienen 1809]"]

    @pytest.mark.parametrize("date, expected_dates, expected_created", [
        ("1808", ["1808"], ""),     # bare string: in dc_date; dc_created unchanged (coerce_list drops it)
        (["1808", "1832"], ["1808", "1832"], "1808"),
        ({"$": "1808"}, ["1808"], ""),                           # a dict is in dc_date, not in dc_created
        (["", "1808", {"$": "1832"}], ["1808", "1832"], "1808"),
    ])
    def test_date_shapes(self, date: Any, expected_dates: list[str], expected_created: str) -> None:
        row = _ws_row(date=date)
        assert row["dc_date"] == expected_dates
        assert row["dc_created"] == expected_created

    def test_issued_real_shape_and_dropped_values(self) -> None:
        row = _ws_row(issued=[{"resource": None, "lang": "de", "$": "1808"},
                              {"resource": "http://example.org/x"},
                              {"resource": None, "$": 1808},
                              7])
        assert row["dc_issued"] == ["1808"]

    def test_no_dates_give_empty_lists(self) -> None:
        row = _ws_row()
        assert (row["dc_date"], row["dc_issued"], row["dc_created"]) == ([], [], "")

    def test_edges_stripped_inner_text_kept(self) -> None:
        row = _ws_row(issued=[{"$": "  1808  [erschienen  1809] "}], date=["\t1808 \n"])
        assert row["dc_issued"] == ["1808  [erschienen  1809]"]
        assert row["dc_date"] == ["1808"]


class TestWerkStagingDateColumnsDuckDB:
    """The table schema, its round trip and old-schema files (spec tests C.5, C.6)."""

    def test_round_trip_has_sixteen_columns(self, tmp_path: Path) -> None:
        duckdb = pytest.importorskip("duckdb")
        run = _ws_cli(tmp_path, _ws_record(date=["1808", "1832"],
                                           issued=[{"resource": None, "lang": "de", "$": "1808"}]))
        assert run.returncode == 0, run.stderr
        con = duckdb.connect(str(tmp_path / "in-werk-staging.duckdb"), read_only=True)
        columns = con.sql("DESCRIBE werk_staging").fetchall()
        row = con.sql("SELECT dc_created, dc_date, dc_issued FROM werk_staging").fetchall()
        con.close()
        from transform.constants import WERK_STAGING_COLUMNS
        assert tuple(c[0] for c in columns) == WERK_STAGING_COLUMNS
        assert len(columns) == 16
        assert [(c[0], c[1]) for c in columns[-2:]] == [("dc_date", "VARCHAR[]"), ("dc_issued", "VARCHAR[]")]
        assert row == [("1808", ["1808", "1832"], ["1808"])]

    def test_old_outdir_file_aborts_the_run(self, tmp_path: Path) -> None:
        duckdb = pytest.importorskip("duckdb")
        con = duckdb.connect(str(tmp_path / "in-werk-staging.duckdb"))
        con.execute(f"CREATE TABLE werk_staging ({_WS_OLD_COLUMNS})")
        con.close()
        run = _ws_cli(tmp_path, _ws_record(date="1808"))
        assert run.returncode == 1
        assert "werk_staging table with other columns (14" in run.stderr

    def test_merge_refuses_mixed_shards(self, tmp_path: Path) -> None:
        duckdb = pytest.importorskip("duckdb")
        from transform.merge import _merge_duckdb
        old, new = tmp_path / "a-werk-staging.duckdb", tmp_path / "b-werk-staging.duckdb"
        con = duckdb.connect(str(old))
        con.execute(f"CREATE TABLE werk_staging ({_WS_OLD_COLUMNS})")
        con.close()
        con = duckdb.connect(str(new))
        con.execute(f"CREATE TABLE werk_staging ({_WS_OLD_COLUMNS}, dc_date VARCHAR[], dc_issued VARCHAR[])")
        con.close()
        for order in ((old, new), (new, old)):
            out = tmp_path / f"merged-{order[0].stem}.duckdb"
            with pytest.raises(ValueError, match="werk_staging columns"):
                _merge_duckdb(list(order), out)

    def test_merge_same_shards_still_merge(self, tmp_path: Path) -> None:
        duckdb = pytest.importorskip("duckdb")
        from transform.merge import _merge_duckdb
        paths = []
        for i in range(2):
            path = tmp_path / f"s{i}-werk-staging.duckdb"
            con = duckdb.connect(str(path))
            con.execute(f"CREATE TABLE werk_staging ({_WS_OLD_COLUMNS}, dc_date VARCHAR[], dc_issued VARCHAR[])")
            con.execute(f"INSERT INTO werk_staging (ddb_obj_id, dc_date) VALUES ('id{i}', ['1808'])")
            con.close()
            paths.append(path)
        assert _merge_duckdb(paths, tmp_path / "merged.duckdb") == 2


# ── draft 32 §G: dc:identifier IRIs as xsd:anyURI literals (cls-D76 amendment, gemea #35) ──────────

_DCID_G = "<http://purl.org/dc/elements/1.1/identifier>"
_ANYURI_G = "<http://www.w3.org/2001/XMLSchema#anyURI>"
_ID_G = "IDENTIFIERANYURITESTRECORD234567"


def _mocho_g(identifier: Any, sector: str, htype: str | None = None,
             rdf_extra: dict[str, Any] | None = None) -> tuple[list[str], dict[str, Any]]:
    mc_map, ht_map, at_map, cpa, lido = _fixture_configs()  # type: ignore[no-untyped-call]
    cho: dict[str, Any] = {"about": f"http://www.deutsche-digitale-bibliothek.de/item/{_ID_G}",
                           "identifier": identifier}
    if htype:
        cho["hierarchyType"] = htype
    rdf: dict[str, Any] = {"ProvidedCHO": cho, **(rdf_extra or {})}
    lines, target_class, _wemi, flags = emit_mocho_triples(
        rdf, f"https://gemea.ise.fiz-karlsruhe.de/mocho/{_ID_G}",
        f"http://www.deutsche-digitale-bibliothek.de/item/{_ID_G}", sector, _MT003,
        mc_map, ht_map, at_map, cpa, lido, GRAPH_MOCHO,
    )
    flags["target_class"] = target_class
    return [line for line in lines if f" {_DCID_G} " in line], flags


class TestDcIdentifierAnyUri:
    """Draft 32 §G.4 tests a–e."""

    @pytest.mark.parametrize("sector, htype, cls", [
        (_SPARTE002, None, "http://rdaregistry.info/Elements/c/C10007"),
        (_SPARTE001, "htype_034", "https://www.ica.org/standards/RiC/ontology#RecordResource"),
    ])
    def test_iri_identifier_becomes_anyuri(self, sector: str, htype: str | None, cls: str) -> None:
        lines, flags = _mocho_g({"resource": "https://example.org/id/1"}, sector, htype)
        assert flags["target_class"] == cls
        expected = (f'<https://gemea.ise.fiz-karlsruhe.de/mocho/{_ID_G}> {_DCID_G} '
                    f'"https://example.org/id/1"^^{_ANYURI_G} <{GRAPH_MOCHO}> .')
        assert lines == [expected]
        assert flags["dc_identifier_iri_as_anyuri"] == 1

    def test_plain_string_uri_stays_plain(self) -> None:
        lines, flags = _mocho_g({"$": "https://example.org/id/2"}, _SPARTE002)
        assert len(lines) == 1 and ' "https://example.org/id/2" ' in lines[0]
        assert "^^" not in lines[0]
        assert flags["dc_identifier_iri_as_anyuri"] == 0

    def test_ddbedm_keeps_the_iri_object(self) -> None:
        rdf: dict[str, Any] = {"ProvidedCHO": {
            "about": f"http://www.deutsche-digitale-bibliothek.de/item/{_ID_G}",
            "identifier": {"resource": "https://example.org/id/1"}}}
        lines = emit_ddbedm_triples(rdf, GRAPH_DDBEDM, set())[0]
        ids = [line for line in lines if f" {_DCID_G} " in line]
        assert ids and all(" <https://example.org/id/1> " in line for line in ids)

    @pytest.mark.parametrize("with_node", [True, False])
    def test_internal_id_is_a_plain_literal(self, with_node: bool) -> None:
        """§H point 2: a bare internal ID is written as delivered, with or without a node in the record."""
        concept_id = "CONCEPTIDFORANYURITEST2345672345"
        extra = {"Concept": [{"about": concept_id, "prefLabel": {"$": "x"}}]} if with_node else None
        lines, flags = _mocho_g({"resource": concept_id}, _SPARTE002, rdf_extra=extra)
        assert len(lines) == 1
        assert f' {_DCID_G} "{concept_id}" ' in lines[0]
        assert "^^" not in lines[0] and "/concept/" not in lines[0]
        assert flags["dc_identifier_internal_id_as_literal"] == 1
        assert flags["dc_identifier_iri_as_anyuri"] == 0
        assert flags["mocho_iri"]["dropped_unindexed"] == 0   # before §H the no-node ID was dropped here

    def test_internal_id_gets_no_derivation_line(self) -> None:
        concept_id = "CONCEPTIDFORANYURITEST2345672345"
        mc_map, ht_map, at_map, cpa, lido = _fixture_configs()  # type: ignore[no-untyped-call]
        rdf: dict[str, Any] = {"ProvidedCHO": {
            "about": f"http://www.deutsche-digitale-bibliothek.de/item/{_ID_G}", "identifier": {"resource": concept_id}},
            "Concept": [{"about": concept_id, "prefLabel": {"$": "x"}}]}
        lines = emit_mocho_triples(
            rdf, f"https://gemea.ise.fiz-karlsruhe.de/mocho/{_ID_G}",
            f"http://www.deutsche-digitale-bibliothek.de/item/{_ID_G}", _SPARTE002, _MT003,
            mc_map, ht_map, at_map, cpa, lido, GRAPH_MOCHO)[0]
        assert not any(f"concept/{concept_id}" in line for line in lines)

    def test_gnd_iri_takes_the_https_form(self) -> None:
        """§H point 1: the anyURI text is the canonical GND IRI; graph/ddbedm keeps the delivered http form."""
        gnd = "http://d-nb.info/gnd/118540238"
        lines, flags = _mocho_g({"resource": gnd}, _SPARTE002)
        expected = (f'<https://gemea.ise.fiz-karlsruhe.de/mocho/{_ID_G}> {_DCID_G} '
                    f'"https://d-nb.info/gnd/118540238"^^{_ANYURI_G} <{GRAPH_MOCHO}> .')
        assert lines == [expected]
        assert flags["dc_identifier_iri_as_anyuri"] == 1
        rdf: dict[str, Any] = {"ProvidedCHO": {
            "about": f"http://www.deutsche-digitale-bibliothek.de/item/{_ID_G}", "identifier": {"resource": gnd}}}
        ddbedm = [line for line in emit_ddbedm_triples(rdf, GRAPH_DDBEDM, set())[0] if f" {_DCID_G} " in line]
        assert ddbedm and all(f" <{gnd}> " in line for line in ddbedm)

    @pytest.mark.parametrize("delivered, text", [
        ('https://example.org/id/a"b', "https://example.org/id/a%22b"),     # sanitised before the guard
        ("https://example.org/id/a\\b", "https://example.org/id/a%5Cb"),
        ("https://example.org/id/ä b", "https://example.org/id/ä%20b"),
    ])
    def test_escaped_character_round_trips(self, delivered: str, text: str) -> None:
        rdflib = pytest.importorskip("rdflib")
        lines, _ = _mocho_g({"resource": delivered}, _SPARTE002)
        assert len(lines) == 1
        graph = rdflib.ConjunctiveGraph()
        graph.parse(data=lines[0], format="nquads")
        (_, _, obj), = list(graph.triples((None, None, None)))
        assert isinstance(obj, rdflib.Literal)
        assert str(obj) == text
        assert str(obj.datatype) == _ANYURI_G[1:-1]

    def test_escape_literal_guards_quote_and_backslash(self) -> None:
        """The guard escapes the IRI text, should a quote or backslash ever reach it unsanitised."""
        from transform.utils import _escape_literal
        assert _escape_literal('a"b\\c') == 'a\\"b\\\\c'


class TestDdbStructuralNamespaceDraft01:
    """Drafts 01 and 03 (#5, #7): hierarchyPosition and aggregationEntity in the DDB-EDM namespace, as hierarchyType.

    Spec: sprint-01 draft 1.
    """

    _DDB = "http://www.deutsche-digitale-bibliothek.de/"
    _ID = "F" * 32
    _OLD = ("http://www.deutsche-digitale-bibliothek.de/hierarchyPosition",
            "http://www.deutsche-digitale-bibliothek.de/aggregationEntity")

    def _streams(self, record: dict[str, Any]) -> dict[str, list[str]]:
        mc_map, ht_map, at_map, cpa, lido = _fixture_configs()  # type: ignore[no-untyped-call]
        streams: dict[str, list[str]] = transform_record(copy.deepcopy(record), None, mc_map, ht_map, at_map,
                                                         cpa, lido)[0]
        return streams

    def _fixture(self, name: str) -> dict[str, Any]:
        with open(_FIXTURES / name, encoding="utf-8") as fh:
            record: dict[str, Any] = json.load(fh)
        return record

    def test_1_cho_writes_both_in_the_ddbedm_namespace(self) -> None:
        cho = {"about": f"{self._DDB}item/{self._ID}", "hierarchyType": "htype_034",
               "hierarchyPosition": "000000000000650", "aggregationEntity": "false"}
        lines = self._streams({"edm": {"RDF": {"ProvidedCHO": cho}}})["ddbedm"]
        subject = f"<{self._DDB}item/{self._ID}>"
        assert f'{subject} <{DDBEDM_NS}hierarchyPosition> "000000000000650" <{GRAPH_DDBEDM}> .' in lines
        assert f'{subject} <{DDBEDM_NS}aggregationEntity> "false" <{GRAPH_DDBEDM}> .' in lines

    def test_2_physical_thing_ancestor_writes_the_ddbedm_namespace(self) -> None:
        parent = "P" * 32
        rdf = {"ProvidedCHO": {"about": f"{self._DDB}item/{self._ID}", "isPartOf": {"resource": parent}},
               "PhysicalThing": [{"about": parent, "hierarchyType": "htype_031",
                                  "hierarchyPosition": "000000000000001"}]}
        lines = self._streams({"edm": {"RDF": rdf}})["ddbedm"]
        hits = [l for l in lines if f" <{DDBEDM_NS}hierarchyPosition> " in l]
        assert len(hits) == 1 and '"000000000000001"' in hits[0]
        assert not hits[0].startswith(f"<{self._DDB}item/{self._ID}>")

    @pytest.mark.parametrize("name", ["br_tag.json", "view_22222G7MCFV667CKZLOK6DHL3SUWYQ4G.json",
                                      "view_JX66EJ2YM7LSVEHMLMCKZXJO2AUZTW5L.json"])
    def test_3_no_line_carries_the_old_iris(self, name: str) -> None:
        streams = self._streams(self._fixture(name))
        assert not [l for lines in streams.values() for l in lines if any(f"<{old}>" in l for old in self._OLD)]

    def test_4_mocho_is_unchanged_and_names_neither_form(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from transform.constants import _DDBEDM_PROP
        record = self._fixture("br_tag.json")
        new = self._streams(record)["mocho"]
        monkeypatch.setitem(_DDBEDM_PROP, "hierarchyPosition", self._OLD[0])
        monkeypatch.setitem(_DDBEDM_PROP, "aggregationEntity", self._OLD[1])
        old = self._streams(record)["mocho"]
        assert new == old
        assert not [l for l in new if "hierarchyPosition" in l or "aggregationEntity" in l]

    def test_5_every_ddb_predicate_is_in_the_ddbedm_namespace(self) -> None:
        from transform.constants import _DDBEDM_EXTRA_PROP, _DDBEDM_PROP
        for table in (_DDBEDM_PROP, _DDBEDM_EXTRA_PROP):
            for key, iri in table.items():
                if iri.startswith(self._DDB):
                    assert iri.startswith(DDBEDM_NS), key
