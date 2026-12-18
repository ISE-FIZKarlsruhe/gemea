"""Unit tests for scripts/analysis/build_agent_link_table.py.

Run: .venv/bin/python -m pytest scripts/tests/test_build_agent_link_table.py -q
"""

import sys
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import build_agent_link_table as balt

GND = "http://d-nb.info/gnd/"

# (sector, obj_id, node_uri, label); every row is an Agent prefLabel
ROWS = [
    (2, "A" * 32, GND + "118540238", "Goethe, Johann Wolfgang von"),
    (2, "B" * 32, "https://d-nb.info/gnd/118540238", "Goethe, Johann Wolfgang von"),   # same ID, https
    (6, "C" * 32, GND + "118540238/", "Goethe, Johann Wolfgang von"),               # trailing slash
    (2, "D" * 32, GND + "111", "Müller, Anna"),
    (2, "E" * 32, GND + "222", "Müller, Anna"),                                     # namesake -> T4
    (7, "F" * 32, GND, "Kiele, Irene"),                                             # bare prefix
    (6, "G" * 32, GND + " 132239914", "Geneleos"),                                  # space in URI
    (6, "H" * 32, GND + "4005728-8http://d-nb.info/gnd/4011882-4", "Fused"),        # concatenated
    (2, "L" * 32, GND + "http://d-nb.info/gnd/118582348", "Mihaly, Jo"),            # doubled prefix
    (2, "M" * 32, "http://deutsche-digitale-bibliothek.de/edm/event/MPIWG:X_p/agent/-1", "Cotta"),  # pseudo-URI
    (2, "N" * 32, GND + "abc", "Malformed"),                                         # GND, no valid ID
    (2, "P" * 32, GND + "4576140-1", "Corporate Body X"),                           # hyphen form
    (7, "J" * 32, "ZPTRZYZX6VPJGEXVYI76BEWJQG43GSOQ", "Ranft-Schinke, Dagmar"),    # record-local ID
    (2, "K" * 32, "http://www.deutsche-digitale-bibliothek.de/organization/" + "Q" * 32, "  Stadtarchiv X  "),
]


def write_root(tmp_path: Path, rows=ROWS, sectors=(2, 6, 7)) -> Path:
    """Write the rows as Agent Parquet partitions under tmp_path/analysis/statements."""
    root = tmp_path / "analysis"
    conn = duckdb.connect()
    conn.execute("CREATE TABLE s (obj_id VARCHAR, class VARCHAR, node_uri VARCHAR, property VARCHAR, "
                 "label VARCHAR, sector BIGINT)")
    for sector, obj_id, uri, label in rows:
        conn.execute("INSERT INTO s VALUES (?, 'Agent', ?, 'prefLabel', ?, ?)", [obj_id, uri, label, sector])
    conn.execute("INSERT INTO s VALUES ('Z', 'Agent', 'http://x.org/1', 'altLabel', 'Not a prefLabel', 2)")
    for sector in sectors:
        folder = root / "statements" / f"sector={sector}" / "class=Agent"
        folder.mkdir(parents=True)
        # like extract_statements: class is stored in the file, sector only in the folder name
        conn.execute(f"COPY (SELECT * EXCLUDE (sector) FROM s WHERE sector = {sector}) "
                     f"TO '{folder}/part-1.parquet' (FORMAT parquet)")
    conn.close()
    return root


def run_build(tmp_path: Path, root: Path, *extra: str) -> Path:
    """Run main() for sectors 2, 6, 7 and return the output path."""
    out = tmp_path / "agents.duckdb"
    code = balt.main(["--root", str(root), "--out", str(out), "--sectors", "2", "6", "7", "--threads", "1", *extra])
    assert code == 0
    return out


def query(out: Path, sql: str):
    """Rows of a query on the built file."""
    with duckdb.connect(str(out), read_only=True) as conn:
        return conn.execute(sql).fetchall()


def test_build_one_uri_in_three_forms_is_t1(tmp_path):
    out = run_build(tmp_path, write_root(tmp_path))

    rows = query(out, "SELECT uri, uri_norm, n_records FROM link_table WHERE label = 'Goethe, Johann Wolfgang von'")

    assert rows == [(GND + "118540238", GND + "118540238", 3)]


def test_build_namesake_with_two_uris_is_t4_and_not_in_link_table(tmp_path):
    out = run_build(tmp_path, write_root(tmp_path))

    tier = query(out, "SELECT tier, n_uris FROM link_tiers WHERE label = 'Müller, Anna'")
    in_table = query(out, "SELECT count(*) FROM link_table WHERE label = 'Müller, Anna'")

    assert tier == [("T4", 2)]
    assert in_table == [(0,)]


@pytest.mark.parametrize("label, reason", [
    ("Kiele, Irene", "bare_prefix"),
    ("Geneleos", "whitespace"),
    ("Fused", "two_schemes"),
    ("Mihaly, Jo", "two_schemes"),
    ("Cotta", "not_gnd_or_ddb_org"),
    ("Malformed", "gnd_id_malformed"),
])
def test_build_invalid_uri_is_rejected_not_linked(tmp_path, label, reason):
    out = run_build(tmp_path, write_root(tmp_path))

    linked = query(out, "SELECT count(*) FROM link_tiers WHERE label = ?".replace("?", f"'{label}'"))
    rejected = query(out, f"SELECT example_label FROM rejected_uris WHERE reason = '{reason}'")

    assert linked == [(0,)]
    assert (label,) in rejected or reason == "two_schemes"


def test_build_record_local_id_is_never_a_link_target(tmp_path):
    out = run_build(tmp_path, write_root(tmp_path))

    rows = query(out, "SELECT count(*) FROM agent_label_uri WHERE label = 'Ranft-Schinke, Dagmar'")

    assert rows == [(0,)]


def test_build_label_is_trimmed_and_other_properties_ignored(tmp_path):
    out = run_build(tmp_path, write_root(tmp_path))

    labels = {r[0] for r in query(out, "SELECT label FROM link_table")}

    assert "Stadtarchiv X" in labels
    assert "Not a prefLabel" not in labels


def test_build_info_counts_match_tables(tmp_path):
    out = run_build(tmp_path, write_root(tmp_path))

    info = dict(query(out, "SELECT key, value FROM build_info"))

    assert info["labels_T1"] == "3"
    assert info["labels_T4"] == "1"
    assert info["rows_link_table"] == "3"
    assert info["sectors"] == "2 6 7"


def test_build_leaves_no_tmp_or_spill_files(tmp_path):
    run_build(tmp_path, write_root(tmp_path))

    leftovers = [p.name for p in tmp_path.iterdir() if p.name.startswith("agents.duckdb.")]

    assert leftovers == []


def test_main_existing_output_without_force_exits_1(tmp_path):
    root = write_root(tmp_path)
    out = tmp_path / "agents.duckdb"
    out.write_text("keep me")

    with pytest.raises(SystemExit) as exc:
        balt.main(["--root", str(root), "--out", str(out), "--sectors", "2", "6", "7"])

    assert exc.value.code == 1
    assert out.read_text() == "keep me"


def test_main_force_overwrites_existing_output(tmp_path):
    root = write_root(tmp_path)
    (tmp_path / "agents.duckdb").write_text("old")

    out = run_build(tmp_path, root, "--force")

    assert query(out, "SELECT count(*) FROM link_table") == [(3,)]


def test_main_dry_run_writes_nothing(tmp_path):
    root = write_root(tmp_path)

    code = balt.main(["--root", str(root), "--out", str(tmp_path / "agents.duckdb"),
                      "--sectors", "2", "6", "7", "--dry-run"])

    assert code == 0
    assert not (tmp_path / "agents.duckdb").exists()


def test_main_missing_sector_exits_1(tmp_path, caplog):
    root = write_root(tmp_path, sectors=(2,))

    with pytest.raises(SystemExit) as exc:
        balt.main(["--root", str(root), "--out", str(tmp_path / "a.duckdb"), "--sectors", "2", "6"])

    assert exc.value.code == 1
    assert "sectors [6]" in caplog.text


def test_main_unknown_sector_is_usage_error(tmp_path):
    with pytest.raises(SystemExit) as exc:
        balt.main(["--root", str(tmp_path), "--out", str(tmp_path / "a.duckdb"), "--sectors", "9"])

    assert exc.value.code == 2


def test_check_link_table_reports_bare_prefix(tmp_path):
    conn = duckdb.connect()
    conn.execute("CREATE TABLE link_table (label VARCHAR, uri VARCHAR)")
    conn.execute("CREATE TABLE link_tiers (label VARCHAR, tier VARCHAR)")
    conn.execute(f"INSERT INTO link_table VALUES ('X', '{GND}')")

    failures = balt.check_link_table(conn)

    assert "bare authority prefix: 1 rows" in failures


@pytest.mark.parametrize("label, form", [
    ("Goethe, Johann Wolfgang von", "gnd_number"),
    ("Corporate Body X", "gnd_hyphen"),
    ("Stadtarchiv X", "ddb_org"),
])
def test_build_link_table_records_uri_form(tmp_path, label, form):
    out = run_build(tmp_path, write_root(tmp_path))

    rows = query(out, f"SELECT uri_form FROM link_table WHERE label = '{label}'")

    assert rows == [(form,)]
