"""Tests for the portal view fields on the object in graph/mocho (sprint-01 draft 51; cls-D69, cls-D71).

"Ausgabe" (flex_bibl_005) → rdam:P30107 "has edition statement", "Erschienen in" (flex_bibl_004) → rdam:P30020
"is part of manifestation", both as RDA datatype variants, plain literals as delivered.
Spec: sprint-01 draft 51.
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from transform.constants import (
    CONFIG_DIR,
    GEMEA_BASE,
    GRAPH_MOCHO,
    OWL_SAMEAS,
    RDAM_DT_EDITION_STATEMENT,
    RDAM_DT_PART_OF_MANIFESTATION,
)
from transform.emitters import emit_view_field_triples
from transform.loaders import (
    load_audio_type2class,
    load_class_prop_alignment,
    load_htype_map,
    load_lido_event_types,
    load_mediatype_class,
    load_speech_subject_terms,
)
from transform.transform import transform_record
from transform.utils import _escape_literal, nest_view_field_counts

_FIXTURES = Path(__file__).parent / "fixtures"
_P30107 = f"<{RDAM_DT_EDITION_STATEMENT}>"
_P30020 = f"<{RDAM_DT_PART_OF_MANIFESTATION}>"
_CHO_NT = f"<{GEMEA_BASE}{'A' * 32}>"
_JX66 = "JX66EJ2YM7LSVEHMLMCKZXJO2AUZTW5L"
_2222 = "22222G7MCFV667CKZLOK6DHL3SUWYQ4G"


@pytest.fixture(scope="module")
def configs() -> tuple[Any, ...]:
    return (
        load_mediatype_class(CONFIG_DIR / "lookup_mediatype_class.csv"),
        load_htype_map(CONFIG_DIR / "lookup_htype_doco_rico.csv"),
        load_audio_type2class(CONFIG_DIR / "audio_type2class.json"),
        load_class_prop_alignment(CONFIG_DIR / "lookup_class_prop_alignment.csv"),
        load_lido_event_types(CONFIG_DIR / "lido_event_types.csv"),
    )


def _fixture(obj_id: str) -> dict[str, Any]:
    with open(_FIXTURES / f"view_{obj_id}.json", encoding="utf-8") as f:
        return json.load(f)


def _run(record: dict[str, Any], configs: tuple[Any, ...]) -> tuple[dict[str, list[str]], dict[str, Any]]:
    mediatype_class, htype_map, audio_type2class, class_prop_align, lido = configs
    streams, _werk, _dispatch, pred_info = transform_record(
        record, None, mediatype_class, htype_map, audio_type2class, class_prop_align, lido,
        speech_terms=load_speech_subject_terms(CONFIG_DIR / "audio_type2class.json"))
    return streams, pred_info


def _field(field_id: str, *contents: Any, name: str = "Ausgabe") -> dict[str, Any]:
    return {"id": field_id, "name": name, "value": [{"content": c, "resource": None} for c in contents]}


def _view(*groups: tuple[str, list[dict[str, Any]]]) -> dict[str, Any]:
    return {"item": {"fields": [{"usage": usage, "field": fields} for usage, fields in groups]}}


def _emit(view: object) -> tuple[list[str], Counter[str]]:
    ctr: Counter[str] = Counter()
    return emit_view_field_triples(view, _CHO_NT, GRAPH_MOCHO, ctr), ctr


def _line(pred: str, value: str, subject: str = _CHO_NT) -> str:
    return f'{subject} {pred} "{_escape_literal(value)}" <{GRAPH_MOCHO}> .'


def _with_pred(lines: list[str], pred: str) -> list[str]:
    return [line for line in lines if f" {pred} " in line]


# ── The two example records ─────────────────────────────────────────────────────────────

class TestExampleRecords:
    def test_ausgabe_gives_one_edition_statement(self, configs: tuple[Any, ...]) -> None:
        streams, pred_info = _run(_fixture(_JX66), configs)
        subject = f"<{GEMEA_BASE}{_JX66}>"
        assert _with_pred(streams["mocho"], _P30107) == [
            f'{subject} {_P30107} "Ächte Ausgabe" <{GRAPH_MOCHO}> .'
        ]
        assert _with_pred(streams["mocho"], _P30020) == []
        counts = nest_view_field_counts(pred_info["view_fields"])
        assert counts["view_edition"] == {"records": 1, "values": 1, "empty_skipped": 0}

    def test_erschienen_in_gives_two_part_of_lines_as_delivered(self, configs: tuple[Any, ...]) -> None:
        streams, pred_info = _run(_fixture(_2222), configs)
        subject = f"<{GEMEA_BASE}{_2222}>"
        assert _with_pred(streams["mocho"], _P30020) == [
            (f'{subject} {_P30020} "Self‐Healing Hydrogels and Cryogels from Biodegradable Polyurethane '
             f'Nanoparticle Crosslinked Chitosan ; volume:7 ; number:3 ; year:2020 ; extent:13" <{GRAPH_MOCHO}> .'),
            f'{subject} {_P30020} "Advanced science ; 7, Heft 3 (2020) (gesamt 13)" <{GRAPH_MOCHO}> .',
        ]
        counts = nest_view_field_counts(pred_info["view_fields"])
        assert counts["view_part_of"] == {"records": 1, "values": 2, "empty_skipped": 0}

    @pytest.mark.parametrize("obj_id", [_JX66, _2222])
    def test_subject_is_the_cho_term_of_graph_mocho(self, configs: tuple[Any, ...], obj_id: str) -> None:
        streams, _ = _run(_fixture(obj_id), configs)
        same_as = [line for line in streams["mocho"] if f" <{OWL_SAMEAS}> " in line]
        view_lines = _with_pred(streams["mocho"], _P30107) + _with_pred(streams["mocho"], _P30020)
        assert len(same_as) == 1 and view_lines
        assert {line.split(" ", 1)[0] for line in view_lines} == {same_as[0].split(" ", 1)[0]}

    @pytest.mark.parametrize("obj_id", [_JX66, _2222])
    def test_other_graphs_unchanged_by_the_view_block(self, configs: tuple[Any, ...], obj_id: str) -> None:
        with_view = _fixture(obj_id)
        without_view = copy.deepcopy(with_view)
        del without_view["view"]
        streams_with, _ = _run(with_view, configs)
        streams_without, _ = _run(without_view, configs)
        assert streams_with["ddbedm"] == streams_without["ddbedm"]
        assert streams_with["prov"] == streams_without["prov"]
        new_lines = _with_pred(streams_with["mocho"], _P30107) + _with_pred(streams_with["mocho"], _P30020)
        assert [line for line in streams_with["mocho"] if line not in new_lines] == streams_without["mocho"]


# ── The emitter on hand-built view blocks ────────────────────────────────────────────────

class TestEmitViewFieldTriples:
    def test_same_value_in_two_usage_groups_gives_one_line(self) -> None:
        view = _view(("display", [_field("flex_bibl_005", "2. Aufl.")]),
                     ("index", [_field("flex_bibl_005", "2. Aufl.")]))
        lines, ctr = _emit(view)
        assert lines == [_line(_P30107, "2. Aufl.")]
        assert nest_view_field_counts(ctr)["view_edition"] == {"records": 1, "values": 1, "empty_skipped": 0}

    def test_same_value_twice_in_one_value_list_gives_one_line(self) -> None:
        lines, ctr = _emit(_view(("display", [_field("flex_bibl_004", "Faust ; 1", "Faust ; 1")])))
        assert lines == [_line(_P30020, "Faust ; 1")]
        assert ctr["view_part_of/values"] == 1

    @pytest.mark.parametrize("value", [
        "3. Aufl. / bearb. von Hans Müller",    # slash and blanks: one value, not split
        ' Ausg. "letzter Hand" \\ A ',          # quote, backslash and outer blanks
        "http://example.org/journal/1",          # URI-like: still a plain literal
    ])
    def test_value_written_whole_as_delivered(self, value: str) -> None:
        lines, _ = _emit(_view(("display", [_field("flex_bibl_005", value)])))
        assert lines == [_line(_P30107, value)]
        assert lines[0].split(" ", 2)[2].startswith('"')

    def test_escaping_is_the_house_literal_escaping(self) -> None:
        lines, _ = _emit(_view(("display", [_field("flex_bibl_005", 'a "b" \\ c')])))
        assert lines == [f'{_CHO_NT} {_P30107} "a \\"b\\" \\\\ c" <{GRAPH_MOCHO}> .']

    def test_br_becomes_a_newline_escape(self) -> None:
        lines, _ = _emit(_view(("display", [_field("flex_bibl_004", "Zeitschrift<br/>Heft 2")])))
        assert lines == [f'{_CHO_NT} {_P30020} "Zeitschrift\\nHeft 2" <{GRAPH_MOCHO}> .']

    def test_other_fields_are_not_written(self) -> None:
        view = _view(("display", [_field("flex_bibl_007", "Elektronische Ausgabe", name="Elektronische Ausgabe"),
                                  _field("flex_bibl_008", "Ächte Ausgabe", name="Ausgabe")]))
        lines, ctr = _emit(view)
        assert lines == []
        assert sum(ctr.values()) == 0

    def test_non_strings_and_blanks_are_skipped_and_counted(self) -> None:
        values = [{"content": None}, {"content": ""}, {"content": "  "}, {"content": 7}, {"content": True},
                  {"content": {}}, "Ächte Ausgabe"]
        view = {"item": {"fields": [{"usage": "display", "field": [{"id": "flex_bibl_005", "value": values}]}]}}
        lines, ctr = _emit(view)
        assert lines == []
        assert nest_view_field_counts(ctr)["view_edition"] == {"records": 0, "values": 0, "empty_skipped": 7}

    def test_string_value_gives_nothing(self) -> None:
        view = {"item": {"fields": [{"usage": "display", "field": [{"id": "flex_bibl_005", "value": "Ausg. A"}]}]}}
        lines, ctr = _emit(view)
        assert lines == []
        assert sum(ctr.values()) == 0

    @pytest.mark.parametrize("view", [None, {}, {"item": None}, {"item": {}}, {"item": {"fields": None}},
                                      "view", [], {"item": {"fields": ["x", 3]}}])
    def test_missing_or_odd_view_gives_nothing(self, view: object) -> None:
        lines, ctr = _emit(view)
        assert lines == []
        assert sum(ctr.values()) == 0

    def test_single_dicts_are_read_as_lists(self) -> None:
        view = {"item": {"fields": {"usage": "display", "field": {
            "id": "flex_bibl_004", "value": {"content": "Advanced science ; 7"}}}}}
        lines, _ = _emit(view)
        assert lines == [_line(_P30020, "Advanced science ; 7")]

    def test_both_fields_in_one_record(self) -> None:
        view = _view(("display", [_field("flex_bibl_004", "Reihe A"), _field("flex_bibl_005", "2. Aufl.")]))
        lines, ctr = _emit(view)
        assert lines == [_line(_P30020, "Reihe A"), _line(_P30107, "2. Aufl.")]
        assert nest_view_field_counts(ctr) == {
            "view_edition": {"records": 1, "values": 1, "empty_skipped": 0},
            "view_part_of": {"records": 1, "values": 1, "empty_skipped": 0},
        }


# ── Records and run stats ──────────────────────────────────────────────────────────

def _record(obj_id: str, mediatype: str = "mt003", view: object = None) -> dict[str, Any]:
    record: dict[str, Any] = {"properties": {"item-id": obj_id}, "edm": {"RDF": {
        "ProvidedCHO": {"about": f"http://www.deutsche-digitale-bibliothek.de/item/{obj_id}",
                        "title": {"$": "Faust"}},
        "Concept": [{"about": "http://ddb.vocnet.org/sparte/sparte002"},
                    {"about": f"http://ddb.vocnet.org/medientyp/{mediatype}"}]}}}
    if view is not None:
        record["view"] = view
    return record


def test_mt007_record_gets_the_lines(configs: tuple[Any, ...]) -> None:
    obj_id = "M" * 32
    streams, _ = _run(_record(obj_id, "mt007", _view(("display", [_field("flex_bibl_005", "2. Aufl.")]))), configs)
    assert _with_pred(streams["mocho"], _P30107) == [_line(_P30107, "2. Aufl.", f"<{GEMEA_BASE}{obj_id}>")]


def test_cli_writes_and_merges_the_run_stats(tmp_path: Path) -> None:
    from transform import merge
    from transform.tools import merge_stats

    jsonl = tmp_path / "in.jsonl"
    records = [
        _record("U" * 32, view=_view(("display", [_field("flex_bibl_005", "2. Aufl.", "")]))),
        _record("V" * 32),
    ]
    jsonl.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    run = subprocess.run([sys.executable, "-m", "transform", "--jsonl", str(jsonl), "--outdir", str(tmp_path)],
                         cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, check=False)
    assert run.returncode == 0, run.stderr
    stats_path = tmp_path / "in-stats.json"
    stats = json.loads(stats_path.read_text(encoding="utf-8"))["records"]
    assert stats["view_edition"] == {"records": 1, "values": 1, "empty_skipped": 1}
    assert stats["view_part_of"] == {"records": 0, "values": 0, "empty_skipped": 0}

    old_shard = tmp_path / "old-stats.json"
    old_shard.write_text(json.dumps({"records": {"processed": 1}}), encoding="utf-8")
    for merged in (merge._merge_stats([stats_path, stats_path, old_shard]),
                   merge_stats.merge([stats_path, stats_path, old_shard])):
        assert merged["records"]["view_edition"] == {"records": 2, "values": 2, "empty_skipped": 2}
        assert merged["records"]["view_part_of"] == {"records": 0, "values": 0, "empty_skipped": 0}
