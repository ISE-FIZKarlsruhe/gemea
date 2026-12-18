"""
Purpose: Unit tests for transform.prescan — extract_record, the graph/prov scan (ProvScan), _write_labels_db.
Usage:   pytest scripts/transform/tests/test_prescan.py -q
Deps:    pytest, pyarrow; duckdb required for TestPrescanProv / TestPrescanConceptLabels /
         TestPrescanAgentLabels (auto-skipped if absent).
Assumes: Run from the gemea project root.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from transform.constants import DDB_ITEM_BASE
from transform.loaders import default_schema_tokens
from transform.prescan import (
    ProvScan,
    _write_labels_db,
    extract_record,
    init_prov_db,
    regenerate_prov_nq,
)


# ── shared helpers ─────────────────────────────────────────────────────────────

def _rec(item_id, *, xslt=None, provider_ddb_id=None, dataset_id=None, cho=None):
    props: dict = {"item-id": item_id}
    if xslt:
        props["mapping-version"] = xslt
    if dataset_id:
        props["dataset-id"] = dataset_id
    prov: dict = {}
    if provider_ddb_id:
        prov["provider-ddb-id"] = provider_ddb_id
    return {
        "properties":    props,
        "provider-info": prov,
        "edm": {"RDF": {"ProvidedCHO": cho or {}}},
    }


def _prescan_prov(records: list[dict[str, Any]], prov_db: Path) -> None:
    """Run prescan's graph/prov part (init step, scan, close) over records."""
    init_prov_db(prov_db)
    scan = ProvScan(prov_db, default_schema_tokens())
    for rec in records:
        scan.add(rec, DDB_ITEM_BASE + rec["properties"]["item-id"])
    scan.close()


# ── TestPrescanProv ────────────────────────────────────────────────────────────

class TestPrescanProv:
    """3 records sharing one XSLT version and two providers."""

    _RECORDS = [
        _rec("OBJ001", xslt="v1.0", provider_ddb_id="prov001"),
        _rec("OBJ002", xslt="v1.0", provider_ddb_id="prov001"),
        _rec("OBJ003", xslt="v1.0", provider_ddb_id="prov002"),
    ]

    def test_prov_entities_count_and_types(self, tmp_path):
        duckdb = pytest.importorskip("duckdb")
        prov_db = tmp_path / "prov.duckdb"
        _prescan_prov(self._RECORDS, prov_db)

        conn = duckdb.connect(str(prov_db))
        rows = conn.execute("SELECT entity_type FROM prov_entities").fetchall()
        conn.close()

        c = Counter(r[0] for r in rows)
        assert len(rows) == 5
        assert c["prov_xslt"]     == 1
        assert c["prov_provider"] == 2
        assert c["prov_ddb"]      == 1
        assert c["prov_graph"]    == 1

    def test_prov_nq_line_count(self, tmp_path):
        # xslt: 4 lines, ddb_agent: 3, prov001: 2, prov002: 2, graph-level: 2 = 13
        # (provider type-only: no names in test fixtures; no href, so no source-record facts)
        pytest.importorskip("duckdb")
        prov_db = tmp_path / "prov.duckdb"
        prov_nq = tmp_path / "prov-shared.nq"
        _prescan_prov(self._RECORDS, prov_db)
        regenerate_prov_nq(prov_db, prov_nq)

        nq_lines = [l for l in prov_nq.read_text().splitlines() if l.strip()]
        assert len(nq_lines) == 13

    def test_prov_nq_idempotent(self, tmp_path):
        """A second prescan on the same DB must give the same regen output as the first."""
        pytest.importorskip("duckdb")
        records = [_rec("OBJ001", xslt="v1.0", provider_ddb_id="prov001")]
        prov_db = tmp_path / "prov.duckdb"
        prov_nq = tmp_path / "prov-shared.nq"

        _prescan_prov(records, prov_db)
        regenerate_prov_nq(prov_db, prov_nq)
        first = prov_nq.read_text()
        _prescan_prov(records, prov_db)
        regenerate_prov_nq(prov_db, prov_nq)
        nq_lines = [l for l in prov_nq.read_text().splitlines() if l.strip()]
        # xslt(4) + ddb_agent(3) + prov001(2) + graph-level(2) = 11
        assert len(nq_lines) == 11
        assert prov_nq.read_text() == first


# ── TestPrescanConceptLabels ────────────────────────────────────────────────────

class TestPrescanConceptLabels:
    """dcType with one locally-resolved URI and one unknown URI."""

    KNOWN_URI   = "http://www.wikidata.org/entity/Q735"
    UNKNOWN_URI = "http://www.wikidata.org/entity/Q999999"

    def _data(self):
        return {
            "properties":    {"item-id": "T001"},
            "provider-info": {},
            "edm": {"RDF": {
                "ProvidedCHO": {
                    "dcType": [
                        {"resource": self.KNOWN_URI},
                        {"resource": self.UNKNOWN_URI},
                    ],
                },
                "Concept": [
                    {"about": self.KNOWN_URI,
                     "prefLabel": [{"$": "Gemälde", "lang": "de"}]},
                ],
            }},
        }

    def test_dc_type_contains_only_resolved_label(self):
        row, _, _ = extract_record(self._data(), {})
        assert row["dc_type"] == [{"name": "Gemälde", "is_ext_uri": True}]

    def test_concept_labels_db_has_unresolved_uri_with_null(self, tmp_path):
        duckdb = pytest.importorskip("duckdb")
        _, cpending, _ = extract_record(self._data(), {})
        db = tmp_path / "concept_labels.duckdb"
        _write_labels_db(db, "concept_labels", cpending)

        conn = duckdb.connect(str(db))
        rows = conn.execute("SELECT uri, label FROM concept_labels").fetchall()
        conn.close()

        assert len(rows) == 1
        assert rows[0][0] == self.UNKNOWN_URI
        assert rows[0][1] is None


# ── TestPrescanAgentLabels ─────────────────────────────────────────────────────

class TestPrescanAgentLabels:
    """dc:creator with GND URI + inline label."""

    GND_URI = "http://d-nb.info/gnd/123456789"
    LABEL   = "Karl Meier"

    def _data(self):
        return {
            "properties":    {"item-id": "T002"},
            "provider-info": {},
            "edm": {"RDF": {
                "ProvidedCHO": {
                    "creator": [{"$": self.LABEL, "resource": self.GND_URI}],
                },
            }},
        }

    def test_agents_list_struct(self):
        row, _, _ = extract_record(self._data(), {})
        assert len(row["agents"]) == 1
        a = row["agents"][0]
        assert a["name"]       == self.LABEL
        assert a["type"]       == "creation"
        assert a["is_ext_uri"] is True

    def test_agent_labels_db_has_uri_and_label(self, tmp_path):
        duckdb = pytest.importorskip("duckdb")
        _, _, apending = extract_record(self._data(), {})
        db = tmp_path / "agent_labels.duckdb"
        _write_labels_db(db, "agent_labels", apending)

        conn = duckdb.connect(str(db))
        rows = conn.execute("SELECT uri, label FROM agent_labels").fetchall()
        conn.close()

        assert len(rows) == 1
        assert rows[0][0] == self.GND_URI
        assert rows[0][1] == self.LABEL


# ── TestAgentsStruct ──────────────────────────────────────────────────────────

class TestAgentsStruct:
    """Creator (GND URI + label), contributor (bare string), LIDO photography participant."""

    _PHOTO_URI   = "http://terminology.lido-schema.org/lido01127"
    _PART_URI    = "http://d-nb.info/gnd/456789123"
    _LIDO_LABELS = {_PHOTO_URI: "photography"}

    def _data(self):
        return {
            "properties":    {"item-id": "T003"},
            "provider-info": {},
            "edm": {"RDF": {
                "ProvidedCHO": {
                    "creator":     [{"$": "Anna Schmidt",
                                     "resource": "http://d-nb.info/gnd/987654321"}],
                    "contributor": [{"$": "Anon Beitrag"}],
                    "hasMet":      [{"resource": "http://urn.test/evt001"}],
                },
                "Event": [{
                    "about":              "http://urn.test/evt001",
                    "hasType":            {"resource": self._PHOTO_URI},
                    "P11_had_participant": [{"resource": self._PART_URI}],
                }],
            }},
        }

    def test_three_agents(self):
        row, _, _ = extract_record(self._data(), self._LIDO_LABELS)
        assert len(row["agents"]) == 3

    def test_agent_types_in_order(self):
        row, _, _ = extract_record(self._data(), self._LIDO_LABELS)
        types = [a["type"] for a in row["agents"]]
        assert types[0] == "creation"
        assert types[1] == "contribution"
        assert types[2] == "photography"

    def test_is_ext_uri_flags(self):
        row, _, _ = extract_record(self._data(), self._LIDO_LABELS)
        agents = row["agents"]
        assert agents[0]["is_ext_uri"] is True   # GND URI
        assert agents[1]["is_ext_uri"] is False  # bare string — no resource key
        assert agents[2]["is_ext_uri"] is True   # GND URI participant

    def test_contributor_with_uri_and_literal_is_ext_uri_true(self):
        """Contributor dict with both $ and GND resource → is_ext_uri=True, name=literal."""
        data = {
            "properties":    {"item-id": "T003b"},
            "provider-info": {},
            "edm": {"RDF": {"ProvidedCHO": {
                "contributor": [{"$": "Max Mustermann",
                                 "resource": "http://d-nb.info/gnd/111111111"}],
            }}},
        }
        row, _, _ = extract_record(data, {})
        assert len(row["agents"]) == 1
        a = row["agents"][0]
        assert a["name"]       == "Max Mustermann"
        assert a["type"]       == "contribution"
        assert a["is_ext_uri"] is True

    def test_publisher_with_uri_and_literal_is_ext_uri_true(self):
        """Publisher dict with both $ and GND resource → is_ext_uri=True. The cortex key is dcPublisher (#21)."""
        data = {
            "properties":    {"item-id": "T003c"},
            "provider-info": {},
            "edm": {"RDF": {"ProvidedCHO": {
                "dcPublisher": [{"$": "Teubner Verlag",
                               "resource": "http://d-nb.info/gnd/222222222"}],
            }}},
        }
        row, _, _ = extract_record(data, {})
        assert len(row["agents"]) == 1
        a = row["agents"][0]
        assert a["name"]       == "Teubner Verlag"
        assert a["type"]       == "publication"
        assert a["is_ext_uri"] is True


# ── TestDatesStruct ────────────────────────────────────────────────────────────

class TestDatesStruct:
    """dc:date bare string, dc:issued, and two LIDO creation TimeSpans (point + range)."""

    _CREATION_URI = "http://terminology.lido-schema.org/lido00012"

    def _data(self):
        return {
            "properties":    {"item-id": "T004"},
            "provider-info": {},
            "edm": {"RDF": {
                "ProvidedCHO": {
                    "date":   {"$": "1850"},
                    "issued": {"$": "1920"},
                    "hasMet": [
                        {"resource": "http://urn.test/ev_point"},
                        {"resource": "http://urn.test/ev_range"},
                    ],
                },
                "Event": [
                    {
                        "about":     "http://urn.test/ev_point",
                        "hasType":   {"resource": self._CREATION_URI},
                        "occuredAt": {"resource": "http://urn.test/ts_point"},
                    },
                    {
                        "about":     "http://urn.test/ev_range",
                        "hasType":   {"resource": self._CREATION_URI},
                        "occuredAt": {"resource": "http://urn.test/ts_range"},
                    },
                ],
                "TimeSpan": [
                    {"about": "http://urn.test/ts_point",
                     "begin": {"$": "1900"}, "end": {"$": "1900"}},
                    {"about": "http://urn.test/ts_range",
                     "begin": {"$": "1900"}, "end": {"$": "1950"}},
                ],
            }},
        }

    def test_date_count(self):
        # dc:date(1) + dc:issued(1) + lido_point(1) + lido_range(1) = 4
        row, _, _ = extract_record(self._data(), {})
        assert len(row["dates"]) == 4

    def test_date_types_present(self):
        row, _, _ = extract_record(self._data(), {})
        types = {d["type"] for d in row["dates"]}
        assert "unknown_event" in types
        assert "publication"   in types
        assert "creation"      in types

    def test_point_in_time_struct(self):
        row, _, _ = extract_record(self._data(), {})
        creation_dates = [d for d in row["dates"] if d["type"] == "creation"]
        point = [d for d in creation_dates if d["value"] is not None]
        assert len(point) == 1
        assert point[0]["value"] == "1900"
        assert point[0]["begin"] is None
        assert point[0]["end"]   is None

    def test_range_struct(self):
        row, _, _ = extract_record(self._data(), {})
        creation_dates = [d for d in row["dates"] if d["type"] == "creation"]
        rng = [d for d in creation_dates if d["value"] is None]
        assert len(rng) == 1
        assert rng[0]["begin"] == "1900"
        assert rng[0]["end"]   == "1950"


# ── TestLangSplit ──────────────────────────────────────────────────────────────

class TestLangSplit:
    """French-tagged title + dc:language=ger → lang_title ≠ lang_obj."""

    def test_lang_title_and_lang_obj(self):
        data = {
            "properties":    {"item-id": "T005"},
            "provider-info": {},
            "edm": {"RDF": {
                "ProvidedCHO": {
                    "title":    {"$": "La Fleur", "lang": "fre"},
                    "language": {"$": "ger"},
                },
            }},
        }
        row, _, _ = extract_record(data, {})
        assert row["lang_title"] == "fre"
        assert row["lang_obj"]   == "ger"


# ── TestSectorMediatypeInt ─────────────────────────────────────────────────────

class TestSectorMediatypeInt:
    """Concept block with sparte006 + mt002 → integer fields."""

    def test_sector_and_mediatype_are_ints(self):
        data = {
            "properties":    {"item-id": "T006"},
            "provider-info": {},
            "edm": {"RDF": {
                "ProvidedCHO": {},
                "Concept": [
                    {"about": "http://ddb.vocnet.org/sparte/sparte006"},
                    {"about": "http://ddb.vocnet.org/medientyp/mt002"},
                ],
            }},
        }
        row, _, _ = extract_record(data, {})
        assert row["sector"]    == 6
        assert row["mediatype"] == 2
        assert isinstance(row["sector"],    int)
        assert isinstance(row["mediatype"], int)


# ── TestDcTypeList ─────────────────────────────────────────────────────────────

class TestDcTypeList:
    """dc_type is always a list, never a bare string."""

    def test_two_literals_produce_list_of_length_two(self):
        data = {
            "properties":    {"item-id": "T007"},
            "provider-info": {},
            "edm": {"RDF": {
                "ProvidedCHO": {
                    "dcType": [{"$": "Buch"}, {"$": "Monografie"}],
                },
            }},
        }
        row, _, _ = extract_record(data, {})
        assert isinstance(row["dc_type"], list)
        assert row["dc_type"] == [
            {"name": "Buch",      "is_ext_uri": False},
            {"name": "Monografie","is_ext_uri": False},
        ]


# ── TestDcTypeExtUri ──────────────────────────────────────────────────────────

class TestDcTypeExtUri:
    """dcType dict with both $ (literal) and resource (external URI) → is_ext_uri=True.

    rdf2jsonld embeds the Concept prefLabel as $ alongside the Concept about URI as
    resource. The original code used `if lit: … elif res:`, so the resource was silently
    discarded and is_ext_uri was always False for literal entries. The fix evaluates
    is_ext from resource independently.
    """

    GND_URI    = "http://d-nb.info/gnd/4023007-2"
    DDB_URI    = "http://ddb.vocnet.org/spartetyp/st001"
    WIKIDATA   = "https://www.wikidata.org/entity/Q11292"

    def _data(self, dc_types):
        return {
            "properties":    {"item-id": "T008"},
            "provider-info": {},
            "edm": {"RDF": {"ProvidedCHO": {"dcType": dc_types}}},
        }

    def test_literal_with_external_uri_is_ext_uri_true(self):
        """$ + non-DDB resource → is_ext_uri=True, name=literal."""
        row, _, _ = extract_record(
            self._data([{"$": "Gemälde", "resource": self.GND_URI}]), {}
        )
        assert row["dc_type"] == [{"name": "Gemälde", "is_ext_uri": True}]

    def test_literal_without_resource_is_ext_uri_false(self):
        """$ with no resource → is_ext_uri=False (plain free-text label)."""
        row, _, _ = extract_record(
            self._data([{"$": "Buch"}]), {}
        )
        assert row["dc_type"] == [{"name": "Buch", "is_ext_uri": False}]

    def test_literal_with_ddb_vocnet_uri_is_ext_uri_false(self):
        """$ + DDB vocnet resource → is_ext_uri=False (vocnet URIs are internal)."""
        row, _, _ = extract_record(
            self._data([{"$": "Text", "resource": self.DDB_URI}]), {}
        )
        assert row["dc_type"] == [{"name": "Text", "is_ext_uri": False}]

    def test_mixed_entries_correct_flags(self):
        """Two entries: one with external URI (→ True), one plain literal (→ False)."""
        row, _, _ = extract_record(
            self._data([
                {"$": "Gemälde",  "resource": self.GND_URI},
                {"$": "Monografie"},
            ]),
            {},
        )
        assert row["dc_type"] == [
            {"name": "Gemälde",   "is_ext_uri": True},
            {"name": "Monografie","is_ext_uri": False},
        ]

    def test_literal_with_wikidata_uri_is_ext_uri_true(self):
        """$ + Wikidata resource → is_ext_uri=True."""
        row, _, _ = extract_record(
            self._data([{"$": "Skulptur", "resource": self.WIKIDATA}]), {}
        )
        assert row["dc_type"] == [{"name": "Skulptur", "is_ext_uri": True}]

    def test_dc_subject_literal_with_external_uri_is_ext_uri_true(self):
        """Same fix applies to dc_subject: $ + non-DDB resource → is_ext_uri=True."""
        data = {
            "properties":    {"item-id": "T009"},
            "provider-info": {},
            "edm": {"RDF": {"ProvidedCHO": {
                "dcSubject": [{"$": "Landschaft", "resource": self.GND_URI}],
            }}},
        }
        row, _, _ = extract_record(data, {})
        assert row["dc_subject"] == [{"name": "Landschaft", "is_ext_uri": True}]

    def test_dc_subject_literal_without_resource_is_ext_uri_false(self):
        """dc_subject: $ with no resource → is_ext_uri=False."""
        data = {
            "properties":    {"item-id": "T010"},
            "provider-info": {},
            "edm": {"RDF": {"ProvidedCHO": {
                "dcSubject": [{"$": "Landschaft"}],
            }}},
        }
        row, _, _ = extract_record(data, {})
        assert row["dc_subject"] == [{"name": "Landschaft", "is_ext_uri": False}]


# ── Draft 39 amendment 1 (gemea #42): bulk inserts, spec 39-20261216 §G.4 ───────────────────────────────────

def _rows(db: Path, table: str) -> list[tuple[Any, ...]]:
    import duckdb
    conn = duckdb.connect(str(db), read_only=True)
    try:
        return sorted(conn.execute(f"SELECT * FROM {table}").fetchall(), key=repr)
    finally:
        conn.close()


class TestBulkInserts:
    def test_g1_append_prov_facts_keeps_every_row_of_both_calls(self, tmp_path: Path) -> None:
        from transform.prescan import append_prov_facts
        db = tmp_path / "prov.duckdb"
        init_prov_db(db)
        first = [("urn:a", "src_type", "x"), ("urn:b", "src_type", "y")]
        second = [("urn:b", "src_type", "y"), ("urn:c", "dataset", "z")]
        append_prov_facts(db, first)
        append_prov_facts(db, second)
        assert _rows(db, "prov_facts") == sorted(first + second, key=repr)   # duplicates kept

    def test_g2_write_prov_db_keeps_an_existing_entity_and_fills_every_column(self, tmp_path: Path) -> None:
        from transform.prescan import PROV_ENTITY_COLUMNS, _write_prov_db
        db = tmp_path / "prov.duckdb"
        init_prov_db(db)
        _write_prov_db(db, {"urn:p1": "prov_provider"}, {"urn:p1": {PROV_ENTITY_COLUMNS[2]: "first"}})
        _write_prov_db(db, {"urn:p1": "prov_provider", "urn:p2": "prov_dataset"},
                       {"urn:p1": {PROV_ENTITY_COLUMNS[2]: "second"}})
        rows = {r[0]: r for r in _rows(db, "prov_entities")}
        assert rows["urn:p1"][2] == "first"   # the existing row is unchanged
        assert len(rows["urn:p2"]) == len(PROV_ENTITY_COLUMNS)
        assert rows["urn:p2"][1] == "prov_dataset" and set(rows["urn:p2"][2:]) == {""}

    def test_g3_labels_null_stays_null_and_the_first_label_wins(self, tmp_path: Path) -> None:
        db = tmp_path / "labels.duckdb"
        _write_labels_db(db, "agent_labels", {"urn:a": None, "urn:b": "B"})
        _write_labels_db(db, "agent_labels", {"urn:a": "late", "urn:b": "other", "urn:c": "C"})
        assert _rows(db, "agent_labels") == [("urn:a", None), ("urn:b", "B"), ("urn:c", "C")]

    def test_g4_empty_rows_change_nothing(self, tmp_path: Path) -> None:
        from transform.prescan import _insert_rows, append_prov_facts
        db = tmp_path / "prov.duckdb"
        init_prov_db(db)
        append_prov_facts(db, [])
        _write_labels_db(tmp_path / "labels.duckdb", "agent_labels", {})
        assert _rows(db, "prov_facts") == [] and not (tmp_path / "labels.duckdb").exists()
        import duckdb
        conn = duckdb.connect(str(db))
        _insert_rows(conn, "prov_facts", ("subject_uri", "kind", "value"), [])
        conn.close()
        assert _rows(db, "prov_facts") == []

    def test_g6_helper_gives_the_rows_executemany_gave(self, tmp_path: Path) -> None:
        import duckdb

        from transform.prescan import _insert_rows
        facts = [(f"urn:s{i % 700}", "kind" if i % 3 else "dataset", None if i % 11 == 0 else f"v{i % 50}")
                 for i in range(1000)]                       # duplicates and NULLs
        labels = [(f"urn:l{i}", None if i % 7 == 0 else f"label {i}") for i in range(1000)]
        preset = [("urn:l1", "kept"), ("urn:l500", None)]   # existing keys: INSERT OR IGNORE keeps them
        results = []
        for mode in ("executemany", "arrow"):
            conn = duckdb.connect(str(tmp_path / f"{mode}.duckdb"))
            conn.execute("CREATE TABLE prov_facts (subject_uri VARCHAR, kind VARCHAR, value VARCHAR)")
            conn.execute("CREATE TABLE agent_labels (uri VARCHAR PRIMARY KEY, label VARCHAR)")
            conn.executemany("INSERT INTO agent_labels VALUES (?, ?)", preset)
            if mode == "executemany":
                conn.executemany("INSERT INTO prov_facts (subject_uri, kind, value) VALUES (?, ?, ?)", facts)
                conn.executemany("INSERT OR IGNORE INTO agent_labels VALUES (?, ?)", labels)
            else:
                _insert_rows(conn, "prov_facts", ("subject_uri", "kind", "value"), facts)
                _insert_rows(conn, "agent_labels", ("uri", "label"), labels, or_ignore=True)
            results.append([sorted(conn.execute(f"SELECT * FROM {t}").fetchall(), key=repr)
                            for t in ("prov_facts", "agent_labels")])
            conn.close()
        assert results[0] == results[1]
        assert ("urn:l1", "kept") in results[1][1] and len(results[1][0]) == 1000

    def test_g_helper_unregisters_its_source_on_an_error(self, tmp_path: Path) -> None:
        import duckdb

        from transform.prescan import _insert_rows
        conn = duckdb.connect(str(tmp_path / "x.duckdb"))
        conn.execute("CREATE TABLE t (a VARCHAR PRIMARY KEY)")
        conn.execute("INSERT INTO t VALUES ('k')")
        with pytest.raises(duckdb.ConstraintException):
            _insert_rows(conn, "t", ("a",), [("k",)])   # plain INSERT on an existing key raises
        with pytest.raises(duckdb.CatalogException):
            conn.execute("SELECT * FROM _insert_rows_src")
        conn.close()
