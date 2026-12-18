"""Tests for alignment_to_sssom.py."""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import alignment_to_sssom as a2s

HEADER = "edm_class,target_class,wemi,edm_prop,target_prop\n"
LOOKUP = HEADER + (
    "edm:ProvidedCHO,rdac:C10007,M,dc:title,rdam:P30134\n"
    "edm:ProvidedCHO,mocho:Manifestation,M,dc:title,rdam:P30134\n"
    "edm:ProvidedCHO,rdac:C10001,W,dc:issued,N/A\n"
    "edm:ProvidedCHO,rico:Record,,dct:isPartOf,rico:isDirectlyIncludedIn\n"
    "edm:Aggregation,,,dcterms:rights,dcterms:rights\n"
)


def write_lookup(tmp_path: Path, text: str = LOOKUP) -> Path:
    path = tmp_path / "lookup.csv"
    path.write_text(text, encoding="utf-8")
    return path


def read_sssom(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    meta = [line[1:] for line in lines if line.startswith("#")]
    table = [line for line in lines if not line.startswith("#")]
    return meta, list(csv.DictReader(table, delimiter="\t"))


def test_read_lookup_skips_rows_without_target_like_the_loader(tmp_path):
    rows, skipped = a2s.read_lookup(write_lookup(tmp_path))

    assert skipped == 1
    assert len(rows) == 4


def test_read_lookup_writes_dct_as_dcterms(tmp_path):
    rows, _ = a2s.read_lookup(write_lookup(tmp_path))

    assert rows[2]["edm_prop"] == "dcterms:isPartOf"


@pytest.mark.parametrize(
    "line, message",
    [
        ("edm:ProvidedCHO,foo:Bar,M,dc:title,rdam:P30134\n", "not declared"),
        ("edm:ProvidedCHO,rdac:C10007,X,dc:title,rdam:P30134\n", "wemi"),
        (",rdac:C10007,M,dc:title,rdam:P30134\n", "must be filled"),
        ("edm:ProvidedCHO,rdac:C10007,M,title,rdam:P30134\n", "not a CURIE"),
    ],
)
def test_read_lookup_rejects_bad_rows(tmp_path, capsys, line, message):
    with pytest.raises(SystemExit) as excinfo:
        a2s.read_lookup(write_lookup(tmp_path, HEADER + line))

    assert excinfo.value.code == 1
    assert message in capsys.readouterr().err


def test_read_lookup_rejects_wrong_columns(tmp_path):
    with pytest.raises(SystemExit):
        a2s.read_lookup(write_lookup(tmp_path, "a,b\n1,2\n"))


def test_build_mappings_gives_one_class_row_per_pair_and_one_property_row_per_lookup_row(tmp_path):
    rows, _ = a2s.read_lookup(write_lookup(tmp_path))

    mappings = a2s.build_mappings(rows, "orcid:0000-0000-0000-0000")

    classes = [m for m in mappings if m["subject_type"] == "owl class"]
    props = [m for m in mappings if m["subject_type"] == "rdf property"]
    assert {(m["subject_id"], m["object_id"]) for m in classes} == {
        ("edm:ProvidedCHO", "rdac:C10007"), ("edm:ProvidedCHO", "mocho:Manifestation"),
        ("edm:ProvidedCHO", "rico:Record"),
    }
    assert len(props) == 4
    assert all(m["predicate_id"] == "skos:closeMatch" for m in mappings)
    assert all(m["mapping_justification"] == "semapv:ManualMappingCuration" for m in mappings)


def test_property_rows_carry_class_context_and_wemi(tmp_path):
    rows, _ = a2s.read_lookup(write_lookup(tmp_path))

    mappings = a2s.build_mappings(rows, "")

    row = next(m for m in mappings if m["object_id"] == "rico:isDirectlyIncludedIn")
    assert (row["ext_subject_class"], row["ext_object_class"], row["ext_wemi_level"]) == (
        "edm:ProvidedCHO", "rico:Record", "")
    aggregation = next(m for m in mappings if m["ext_subject_class"] == "edm:Aggregation")
    assert aggregation["ext_object_class"] == ""


def test_main_writes_valid_looking_sssom(tmp_path):
    out = tmp_path / "set.sssom.tsv"

    code = a2s.main(["--csv", str(write_lookup(tmp_path)), "--out", str(out)])

    meta, table = read_sssom(out)
    assert code == 0
    assert f"mapping_set_id: {a2s.MAPPING_SET_ID}" in meta
    assert "license: https://creativecommons.org/licenses/by/4.0/" in meta
    assert any(line.startswith("  dcterms: ") for line in meta)
    assert not any(line.startswith(("  skos: ", "  dct: ")) for line in meta)
    assert "    property: gemeamap:ext_wemi_level" in meta
    assert len(table) == 3 + 4
    assert list(table[0]).index("subject_id") == 0


def test_main_curie_map_declares_every_prefix_used(tmp_path):
    out = tmp_path / "set.sssom.tsv"
    a2s.main(["--csv", str(write_lookup(tmp_path)), "--out", str(out)])

    meta, table = read_sssom(out)

    declared = {line.split(":")[0].strip() for line in meta[1:] if line.startswith("  ") and not line.startswith("  -")}
    used = {value.split(":")[0] for row in table for key, value in row.items()
            if value and key in ("subject_id", "object_id", "author_id", "ext_subject_class", "ext_object_class")}
    assert used - a2s.BUILT_IN <= declared


def test_main_omits_author_column_when_creator_id_is_empty(tmp_path):
    out = tmp_path / "set.sssom.tsv"

    a2s.main(["--csv", str(write_lookup(tmp_path)), "--out", str(out), "--creator-id", ""])

    meta, table = read_sssom(out)
    assert "author_id" not in table[0]
    assert "creator_id:" not in meta


def test_main_refuses_to_overwrite_without_force(tmp_path):
    out = tmp_path / "set.sssom.tsv"
    out.write_text("keep", encoding="utf-8")

    with pytest.raises(SystemExit) as excinfo:
        a2s.main(["--csv", str(write_lookup(tmp_path)), "--out", str(out)])

    assert excinfo.value.code == 1
    assert out.read_text(encoding="utf-8") == "keep"


def test_main_dry_run_writes_nothing(tmp_path):
    out = tmp_path / "set.sssom.tsv"

    code = a2s.main(["--csv", str(write_lookup(tmp_path)), "--out", str(out), "--dry-run"])

    assert code == 0
    assert not out.exists()


def test_main_rejects_bad_date_with_exit_2(tmp_path):
    with pytest.raises(SystemExit) as excinfo:
        a2s.main(["--csv", str(write_lookup(tmp_path)), "--publication-date", "17.12.2026"])

    assert excinfo.value.code == 2


def test_output_parses_with_sssom_py(tmp_path):
    sssom_io = pytest.importorskip("sssom.parsers")
    out = tmp_path / "set.sssom.tsv"
    a2s.main(["--csv", str(write_lookup(tmp_path)), "--out", str(out)])

    msdf = sssom_io.parse_sssom_table(str(out))

    assert len(msdf.df) == 7
    assert set(msdf.df["predicate_id"]) == {"skos:closeMatch"}


@pytest.mark.parametrize("value, expected", [("2.0", '"2.0"'), ("1", '"1"'), ("2026-12-17", '"2026-12-17"'),
                                             ("v2.0", "v2.0"), ("a: b", '"a: b"')])
def test_yaml_scalar_quotes_values_yaml_would_not_read_as_strings(value, expected):
    assert a2s.yaml_scalar(value) == expected


def test_main_writes_versions_as_yaml_strings(tmp_path):
    out = tmp_path / "set.sssom.tsv"

    a2s.main(["--csv", str(write_lookup(tmp_path)), "--out", str(out)])

    meta, _ = read_sssom(out)
    assert 'mapping_set_version: "2.0"' in meta
    assert 'object_source_version: "2.0"' in meta


def test_property_rows_repeat_class_context_in_comment(tmp_path):
    rows, _ = a2s.read_lookup(write_lookup(tmp_path))

    mappings = a2s.build_mappings(rows, "")

    row = next(m for m in mappings if m["object_id"] == "rico:isDirectlyIncludedIn")
    assert row["comment"] == "in the context of edm:ProvidedCHO -> rico:Record"
    title = next(m for m in mappings if m["ext_object_class"] == "rdac:C10007")
    assert title["comment"] == "in the context of edm:ProvidedCHO -> rdac:C10007, WEMI level M"
