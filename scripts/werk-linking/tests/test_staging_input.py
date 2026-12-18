"""Tests for staging_input.py: the transform's Werk staging table as Werk linking step 1 input."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import staging_input as si

STAGED = [
    ("faust", "Faust, 2. Theil", "work", ["https://d-nb.info/gnd/118540238"], []),
    ("noten", "Lieder ohne Worte", "music", [], ["Mendelssohn Bartholdy, Felix"]),
    ("anon", "Gedichte", "work", [], []),
    ("anon2", "Hymnen", "work", [], []),
]
# obj_id, property, label, target_uri; class and sector come from the folder names, as in the layer.
CHO_ROWS = [
    ("anon", "contributor", "Schilling, Tom", "http://d-nb.info/gnd/118755013"),
    ("anon", "contributor", "Schilling, Tom", "http://d-nb.info/gnd/118755013"),
    ("anon2", "contributor", "Rögner, Heinz", None),
    ("faust", "contributor", "Eckermann, Johann Peter", "http://d-nb.info/gnd/118528572"),
    ("faust", "creator", "Goethe", "http://d-nb.info/gnd/118540238"),
    ("other", "contributor", "Not staged", "http://d-nb.info/gnd/1"),
    ("anon", "hasType", "Theaterzettel", None),
    ("anon", "hasType", "Text", None),
    ("faust", "hasType", "Monografie", None),
]
# obj_id, sector, hierarchy_type: the layer's objects table.
OBJECTS = [("faust", 2, "htype_021"), ("noten", 2, None), ("anon", 1, "htype_026"), ("anon2", 1, "htype_026")]


# dc_issued, dc_date per staged record, as the release staging delivers them (empty values included).
DATES = {"faust": (["1832"], ["1832", "", "um 1830"]), "noten": ([], ["1845"]), "anon": (None, None), "anon2": ([""], [])}


def make_staging(path: Path, with_types: bool = False, with_dates: bool = False) -> Path:
    conn = duckdb.connect(str(path))
    types = ", sector INTEGER, htype VARCHAR, has_type VARCHAR[], has_type_label VARCHAR[]" if with_types else ""
    # dc_date before dc_issued: the reader must go by name, not position.
    dates = ", dc_date VARCHAR[], dc_issued VARCHAR[]" if with_dates else ""
    conn.execute(
        "CREATE TABLE werk_staging (ddb_obj_id VARCHAR PRIMARY KEY, cho_uri VARCHAR, dc_title VARCHAR, "
        f"type_group VARCHAR, creator_uris VARCHAR[], creator_literals VARCHAR[]{types}{dates})"
    )
    for obj_id, title, group, uris, literals in STAGED:
        values = [obj_id, "", title, group, uris, literals]
        values += [7, "htype_099", ["OBSDFVTOV7SIHIHUDRBXZJ46PWV3LS52", "http://ddb.vocnet.org/hierarchietyp/ht026"],
                   ["Theaterzettel", "Text"]] if with_types else []  # fmt: skip
        values += [DATES[obj_id][1], DATES[obj_id][0]] if with_dates else []
        conn.execute(f"INSERT INTO werk_staging VALUES ({', '.join('?' * len(values))})", values)
    conn.close()
    return path


def make_layer(root: Path) -> Path:
    cho = root / "statements" / "sector=2" / "class=ProvidedCHO"
    agent = root / "statements" / "sector=2" / "class=Agent"
    cho.mkdir(parents=True)
    agent.mkdir(parents=True)
    columns = list(zip(*CHO_ROWS))
    table = pa.table({name: pa.array(col, pa.string()) for name, col in zip(["obj_id", "property", "label", "target_uri"], columns)})
    pq.write_table(table, cho / "part-0.parquet")
    pq.write_table(table.slice(0, 1), agent / "part-0.parquet")
    for sector in sorted({row[1] for row in OBJECTS}):
        folder = root / "objects" / f"sector={sector}"
        folder.mkdir(parents=True)
        rows = [row for row in OBJECTS if row[1] == sector]
        pq.write_table(pa.table({"obj_id": [r[0] for r in rows], "hierarchy_type": pa.array([r[2] for r in rows], pa.string())}),
                       folder / "part-0.parquet")  # fmt: skip
    (root / "_manifest").mkdir()
    (root / "_manifest" / "jsonl=items.jsonl").write_text("{}\n")
    return root


@pytest.fixture
def inputs(tmp_path):
    return make_staging(tmp_path / "staging.duckdb"), make_layer(tmp_path / "layer")


def test_gnd_uris_become_https_and_others_stay():
    assert si.https_gnd("http://d-nb.info/gnd/118540238") == "https://d-nb.info/gnd/118540238"
    assert si.https_gnd("https://d-nb.info/gnd/1") == "https://d-nb.info/gnd/1"
    assert si.https_gnd("http://example.org/x") == "http://example.org/x"


def test_staged_row_becomes_a_step1_row_with_its_type_group():
    row = si.step1_row({"ddb_obj_id": "x", "dc_title": None, "type_group": "music",
                        "creator_uris": ["http://d-nb.info/gnd/1"], "creator_literals": ["Name"]}, [])  # fmt: skip
    assert row["title"] == "" and row["type_group"] == "music"
    assert row["dc_creator"] == [{"label": "", "uri": "https://d-nb.info/gnd/1"}, {"label": "Name", "uri": ""}]
    assert (row["hierarchy_type"], row["dc_type"], row["lang"]) == ("", "", "")
    assert (row["sector"], row["has_type"]) == (None, [])
    assert (row["dc_issued"], row["dc_date"]) == ([], [])


def test_types_come_from_the_layer_when_staging_lacks_them(inputs):
    _, layer = inputs
    types = si.read_types(layer, ["faust", "noten", "anon"])
    assert types["anon"] == {"sector": 1, "htype": "htype_026", "has_type": ["Text", "Theaterzettel"]}
    assert types["faust"] == {"sector": 2, "htype": "htype_021", "has_type": ["Monografie"]}
    assert types["noten"] == {"sector": 2, "htype": None, "has_type": []}
    assert "anon2" not in types


def test_staging_with_has_type_but_no_labels_falls_back_on_the_layer(tmp_path, inputs):
    _, layer = inputs
    path = make_staging(tmp_path / "unlabelled.duckdb")
    conn = duckdb.connect(str(path))
    conn.execute("ALTER TABLE werk_staging ADD COLUMN sector INTEGER")
    conn.execute("ALTER TABLE werk_staging ADD COLUMN htype VARCHAR")
    conn.execute("ALTER TABLE werk_staging ADD COLUMN has_type VARCHAR[]")
    conn.close()
    out = tmp_path / "unlabelled.parquet"
    assert si.main(["--staging", str(path), "--analysis-root", str(layer), "--output", str(out)]) == 0
    assert json.loads((tmp_path / "unlabelled.json").read_text())["types_from"] == "analysis_layer"
    assert pq.read_table(out).column("has_type").to_pylist()[0] == ["Text", "Theaterzettel"]


def test_staged_type_labels_are_read_and_win_over_the_layer(tmp_path, inputs):
    _, layer = inputs
    staging = make_staging(tmp_path / "typed.duckdb", with_types=True)
    staged, staged_types, _ = si.read_staging(staging)
    assert staged_types and staged[0]["has_type"] == ["Theaterzettel", "Text"]
    out = tmp_path / "typed.parquet"
    assert si.main(["--staging", str(staging), "--analysis-root", str(layer), "--output", str(out)]) == 0
    row = pq.read_table(out).to_pylist()[0]
    assert (row["sector"], row["hierarchy_type"], row["has_type"]) == (7, "htype_099", ["Theaterzettel", "Text"])
    assert json.loads((tmp_path / "typed.json").read_text())["types_from"] == "werk_staging"


def test_contributors_are_staged_cho_contributors_only_deduplicated_and_https(inputs):
    _, layer = inputs
    found = si.read_contributors(layer, ["faust", "anon", "anon2", "noten"])
    assert found["anon"] == [{"label": "Schilling, Tom", "uri": "https://d-nb.info/gnd/118755013"}]
    assert found["anon2"] == [{"label": "Rögner, Heinz", "uri": ""}]
    assert found["faust"] == [{"label": "Eckermann, Johann Peter", "uri": "https://d-nb.info/gnd/118528572"}]
    assert "noten" not in found and "other" not in found


def test_counts_split_records_by_creator_and_contributor(inputs):
    staging, layer = inputs
    staged, _, _ = si.read_staging(staging)
    contributors = si.read_contributors(layer, [s["ddb_obj_id"] for s in staged])
    counts = si.count_rows([si.step1_row(s, contributors.get(s["ddb_obj_id"], [])) for s in staged])
    assert counts == {
        "records": 4, "with_creator": 2, "without_creator": 2, "without_creator_with_contributor": 2,
        "without_creator_with_gnd_contributor": 1, "with_contributor": 3,
    }  # fmt: skip


def test_main_writes_the_input_the_counts_and_the_record(inputs, tmp_path):
    staging, layer = inputs
    out = tmp_path / "input.parquet"
    assert si.main(["--staging", str(staging), "--analysis-root", str(layer), "--output", str(out)]) == 0
    table = pq.read_table(out)
    assert table.column_names == [
        "obj_id", "title", "hierarchy_type", "dc_type", "lang", "dc_creator", "dc_contributor", "type_group", "sector", "has_type", "dc_issued", "dc_date",
    ]  # fmt: skip
    # Ordered by obj_id, not by insert order (faust, noten, anon, anon2): rowid order depends on
    # the transform's sharding and INSERT OR REPLACE (SPRINT GEMEA, 2026-12-16).
    assert table.column("obj_id").to_pylist() == ["anon", "anon2", "faust", "noten"]
    assert table.column("sector").to_pylist() == [1, 1, 2, 2]
    assert table.column("has_type").to_pylist() == [["Text", "Theaterzettel"], [], ["Monografie"], []]
    assert (tmp_path / "input_counts.csv").read_text().splitlines()[1] == "records,4"
    record = json.loads((tmp_path / "input.json").read_text())
    assert record["staging"]["sha256"] == si.sha256(staging)
    assert record["output"]["sha256"] == si.sha256(out)
    assert record["types_from"] == "analysis_layer"


def test_dry_run_writes_nothing(inputs, tmp_path):
    staging, layer = inputs
    out = tmp_path / "input.parquet"
    assert si.main(["--staging", str(staging), "--analysis-root", str(layer), "--output", str(out), "--dry-run"]) == 0
    assert not out.exists() and not (tmp_path / "input_counts.csv").exists()


def test_existing_output_is_refused_unless_forced(inputs, tmp_path):
    staging, layer = inputs
    args = ["--staging", str(staging), "--analysis-root", str(layer), "--output", str(tmp_path / "input.parquet")]
    assert si.main(args) == 0
    with pytest.raises(SystemExit) as stop:
        si.main(args)
    assert stop.value.code == 1
    assert si.main([*args, "--force"]) == 0


def test_missing_staging_file_stops(tmp_path, inputs):
    _, layer = inputs
    with pytest.raises(SystemExit) as stop:
        si.main(["--staging", str(tmp_path / "nope.duckdb"), "--analysis-root", str(layer), "--output", str(tmp_path / "x.parquet")])
    assert stop.value.code == 1


def test_output_must_be_parquet(inputs, tmp_path):
    staging, layer = inputs
    with pytest.raises(SystemExit) as stop:
        si.main(["--staging", str(staging), "--analysis-root", str(layer), "--output", str(tmp_path / "x.csv")])
    assert stop.value.code == 2


def test_staged_dates_are_read_by_name_in_delivery_order_without_empty_values(tmp_path, inputs):
    _, layer = inputs
    staging = make_staging(tmp_path / "dated.duckdb", with_dates=True)
    _, _, staged_dates = si.read_staging(staging)
    assert staged_dates == ["dc_issued", "dc_date"]
    out = tmp_path / "dated.parquet"
    assert si.main(["--staging", str(staging), "--analysis-root", str(layer), "--output", str(out)]) == 0
    table = pq.read_table(out)
    assert table.column("dc_issued").to_pylist() == [[], [], ["1832"], []]
    assert table.column("dc_date").to_pylist() == [[], [], ["1832", "um 1830"], ["1845"]]
    record = json.loads((tmp_path / "dated.json").read_text())
    assert record["dates_from"] == {"dc_issued": "werk_staging", "dc_date": "werk_staging"}


def test_staging_without_dates_gives_empty_lists_and_records_them_absent(inputs, tmp_path, caplog):
    staging, layer = inputs
    out = tmp_path / "undated.parquet"
    assert si.main(["--staging", str(staging), "--analysis-root", str(layer), "--output", str(out)]) == 0
    assert pq.read_table(out).column("dc_date").to_pylist() == [[], [], [], []]
    assert json.loads((tmp_path / "undated.json").read_text())["dates_from"] == {"dc_issued": "absent", "dc_date": "absent"}
    assert "werk_staging has no dc_issued, dc_date" in caplog.text


def test_staging_with_only_one_date_column_reads_it_and_marks_the_other_absent(tmp_path, inputs):
    _, layer = inputs
    path = make_staging(tmp_path / "half.duckdb")
    conn = duckdb.connect(str(path))
    conn.execute("ALTER TABLE werk_staging ADD COLUMN dc_date VARCHAR[]")
    conn.execute("UPDATE werk_staging SET dc_date = ['1808'] WHERE ddb_obj_id = 'faust'")
    conn.close()
    out = tmp_path / "half.parquet"
    assert si.main(["--staging", str(path), "--analysis-root", str(layer), "--output", str(out)]) == 0
    dates = {row["obj_id"]: row["dc_date"] for row in pq.read_table(out).to_pylist()}
    assert dates == {"faust": ["1808"], "noten": [], "anon": [], "anon2": []}
    assert json.loads((tmp_path / "half.json").read_text())["dates_from"] == {"dc_issued": "absent", "dc_date": "werk_staging"}
