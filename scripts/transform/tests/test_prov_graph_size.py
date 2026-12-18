"""
Purpose: Tests for sprint-01 draft 39 `graph/prov size` (gemea #42): D19 items 1–4 and amendment in
         emit_prov_triples, prescan (prov_entities, prov_facts), regenerate_prov_nq, the worker and the run
         script. Test names carry the spec's numbers T1–T20 (sprint-01 draft 39).
Usage:   cd scripts && python -m pytest transform/tests/test_prov_graph_size.py -q
Deps:    pytest, duckdb, pyarrow (prescan CLI tests).
Assumes: The fixture prov_ASVJMB4F343CRM2O4JSZU3LQZUQLCIFM.json is the DDB record of §A (Münze, 4 Pfennig, 1762).
"""

from __future__ import annotations

import copy
import gzip
import itertools
import json
import logging
import re
import sqlite3
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from transform import prescan
from transform.constants import (
    CONFIG_DIR,
    DCTERMS_CONFORMS_TO,
    DCTERMS_IS_PART_OF,
    DCTERMS_REF,
    DCTERMS_SUBJECT,
    DCTERMS_TYPE,
    DDB_ITEM_BASE,
    GRAPH_DDBEDM,
    GRAPH_MOCHO,
    GRAPH_PROV,
    OWL_VERSION_INFO,
    PROV_ATTRIBUTED,
    PROV_DERIVED,
    RDF_TYPE,
    RDFS_LABEL,
)
from transform.emitters import emit_prov_triples
from transform.loaders import default_schema_tokens, load_schema_tokens
from transform.prescan import (
    ProvScan,
    StaleProvDbError,
    init_prov_db,
    regenerate_prov_nq,
)
from transform.transform import transform_record
from transform.utils import UnknownSourceTypeError, is_safe_absolute_iri

FIXTURES = Path(__file__).parent / "fixtures"
SCRIPTS = Path(__file__).resolve().parents[2]
REPO = SCRIPTS.parent
TOKENS = default_schema_tokens()
ITEM = "ASVJMB4F343CRM2O4JSZU3LQZUQLCIFM"
LIDO = "http://www.lido-schema.org/"
METS = "http://www.loc.gov/METS/"
API = "https://api.deutsche-digitale-bibliothek.de/2/"
DS = "72505183840680216fdaQ"
SRC_PREDS = {f"<{RDF_TYPE}>", f"<{DCTERMS_IS_PART_OF}>", f"<{DCTERMS_CONFORMS_TO}>"}
STALE_MSG = "is from an older prescan; delete it and rerun phase 0"
_IRI_TERM = re.compile(r"<([^>]*)>")

with open(FIXTURES / f"prov_{ITEM}.json", encoding="utf-8") as _fh:
    ASVJ: dict[str, Any] = json.load(_fh)


# ── helpers ────────────────────────────────────────────────────────────────────

_KEEP = object()


def rec(item: str = ITEM, *, dataset: Any = _KEEP, map_ver: Any = _KEEP, revision: Any = _KEEP,
        rtype: Any = _KEEP, href: Any = _KEEP, ref: Any = _KEEP, provider: dict[str, str] | None = None,
        binaries: Any = _KEEP) -> dict[str, Any]:
    """A copy of ASVJMB4F with the given fields replaced; href and ref follow the item unless given."""
    r = copy.deepcopy(ASVJ)
    props, src = r["properties"], r["source"]["description"]["record"]
    props["item-id"] = item
    for key, value in (("dataset-id", dataset), ("mapping-version", map_ver), ("revision-id", revision)):
        if value is not _KEEP:
            props[key] = value
    if rtype is not _KEEP:
        src["type"] = rtype
    src["href"] = f"/items/{item}/source/record" if href is _KEEP else href
    src["ref"] = item if ref is _KEEP else ref
    if provider:
        r["provider-info"].update(provider)
    if binaries is not _KEEP:
        r["binaries"] = binaries
    return r


def cho(r: dict[str, Any]) -> str:
    return DDB_ITEM_BASE + str(r["properties"]["item-id"])


def emit(r: dict[str, Any], emitted: dict[str, str] | None = None, counters: Counter[str] | None = None,
         **kw: Any) -> list[str]:
    return emit_prov_triples(r, cho(r), GRAPH_PROV, emitted, counters, tokens=TOKENS, **kw)


def spo(line: str) -> tuple[str, str, str]:
    """Subject, predicate and object of an N-Quads line in graph/prov."""
    body = line[: -len(f" <{GRAPH_PROV}> .")]
    s, p, o = body.split(" ", 2)
    return s, p, o


def with_subject(lines: list[str], subject: str) -> list[str]:
    return [line for line in lines if line.startswith(f"<{subject}> ")]


def with_pred(lines: list[str], pred: str) -> list[str]:
    return [line for line in lines if f" <{pred}> " in line]


def src_iri(item: str = ITEM) -> str:
    return f"{API}items/{item}/source/record"


def is_binary(line: str) -> bool:
    s, p, _ = spo(line)
    return s.startswith(f"<{API}") and p not in SRC_PREDS


def is_cho(line: str) -> bool:
    return line.startswith(f"<{DDB_ITEM_BASE}")


def single_process(records: list[dict[str, Any]], counters: Counter[str] | None = None) -> list[str]:
    emitted: dict[str, str] = {}
    out: list[str] = []
    for r in records:
        out += emit(r, emitted, counters)
    return out


def prescan_db(records: list[dict[str, Any]], db: Path) -> None:
    init_prov_db(db)
    scan = ProvScan(db, TOKENS)
    for r in records:
        scan.add(r, cho(r))
    scan.close()


def parallel(records: list[dict[str, Any]], tmp_path: Path, workers: int = 2) -> tuple[list[str], list[list[str]]]:
    """Prescan, regen, then workers with the loaded prov_entities and skip_facts: (shared lines, worker lines)."""
    import duckdb
    db = tmp_path / "prov.duckdb"
    prescan_db(records, db)
    out = tmp_path / "prov-shared.nq"
    regenerate_prov_nq(db, out)
    conn = duckdb.connect(str(db), read_only=True)
    loaded = dict(conn.execute("SELECT uri, entity_type FROM prov_entities").fetchall())
    conn.close()
    worker_out: list[list[str]] = []
    for w in range(workers):
        emitted = dict(loaded)
        lines: list[str] = []
        for r in records[w::workers]:
            lines += emit(r, emitted, skip_facts=True)
        worker_out.append(lines)
    return out.read_text(encoding="utf-8").splitlines(), worker_out


def bad_terms(lines: list[str]) -> list[str]:
    return [t for line in lines for t in _IRI_TERM.findall(line) if not is_safe_absolute_iri(t)]


def make_sqlite(path: Path, records: list[dict[str, Any]]) -> None:
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE objs (uid TEXT, bufgz BLOB)")
    conn.executemany("INSERT INTO objs VALUES (?, ?)",
                     [(r["properties"]["item-id"], gzip.compress(json.dumps(r).encode())) for r in records])
    conn.commit()
    conn.close()


def run_prescan(tmp_path: Path, db: Path, prov_db: Path, tag: str = "s",
                labels_tag: str | None = None) -> subprocess.Popen[str]:
    """One prescan subprocess; labels_tag names label DBs shared with another process (default: its own)."""
    lt = labels_tag or tag
    args = [sys.executable, "-m", "transform.prescan", "--db", str(db), "--prov-db", str(prov_db),
            "--concept-labels-db", str(tmp_path / f"{lt}-concepts.duckdb"),
            "--agent-labels-db", str(tmp_path / f"{lt}-agents.duckdb"),
            "--lido", str(CONFIG_DIR / "lido_event_types.csv"),
            "--parquet-out", str(tmp_path / f"{tag}.parquet")]
    return subprocess.Popen(args, cwd=SCRIPTS, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def run_worker(tmp_path: Path, records: list[dict[str, Any]], *extra: str) -> subprocess.CompletedProcess[str]:
    jsonl = tmp_path / "in.jsonl"
    jsonl.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return subprocess.run([sys.executable, "-m", "transform", "--jsonl", str(jsonl), "--outdir",
                           str(tmp_path / "out"), *extra], cwd=SCRIPTS, capture_output=True, text=True, check=False)


# ── T1–T12: emit_prov_triples ──────────────────────────────────────────────────

class TestChoLines:
    def test_t1_cho_lines_for_a_full_record(self) -> None:
        lines = emit(ASVJ, {})
        c = f"<{cho(ASVJ)}>"
        assert with_subject(lines, cho(ASVJ)) == [
            f"{c} <{PROV_DERIVED}> <{src_iri()}> <{GRAPH_PROV}> .",
            f"{c} <{DCTERMS_IS_PART_OF}> <urn:ddbedm:edm-set:{DS}:lido:6.8:23> <{GRAPH_PROV}> .",
            (f'{c} <http://www.w3.org/ns/prov#generatedAtTime> "2025-05-19T09:59:46+0200"'
             f'^^<http://www.w3.org/2001/XMLSchema#dateTime> <{GRAPH_PROV}> .'),
        ]

    def test_t1_whole_output_matches_section_a(self) -> None:
        lines = emit(ASVJ, {})
        assert len(lines) == 39 and len(set(lines)) == 39

    def test_t2_reference_to_another_item_is_kept(self) -> None:
        other = "OTHERITEM000000000000000000000000"
        lines = with_pred(emit(rec(ref=other)), DCTERMS_REF)
        assert lines == [f"<{cho(ASVJ)}> <{DCTERMS_REF}> <{DDB_ITEM_BASE}{other}> <{GRAPH_PROV}> ."]

    def test_t3_no_mapping_version_no_revision(self) -> None:
        lines = emit(rec(map_ver="", revision=""))
        assert not with_pred(with_subject(lines, cho(ASVJ)), DCTERMS_IS_PART_OF)
        assert not [line for line in lines if "urn:ddbedm:edm-set:" in line or "urn:ddbedm:xslt:" in line]
        own = with_subject(lines, cho(ASVJ))
        assert not with_pred(own, PROV_ATTRIBUTED) and not with_pred(own, OWL_VERSION_INFO)

    def test_t4a_revision_empty_keeps_the_attribution(self) -> None:
        own = with_subject(emit(rec(revision="")), cho(ASVJ))
        assert with_pred(own, PROV_ATTRIBUTED) == [
            f"<{cho(ASVJ)}> <{PROV_ATTRIBUTED}> <urn:ddbedm:xslt:lido:6.8> <{GRAPH_PROV}> ."]
        assert not with_pred(own, OWL_VERSION_INFO) and not with_pred(own, DCTERMS_IS_PART_OF)

    def test_t4b_mapping_version_empty_keeps_the_revision(self) -> None:
        own = with_subject(emit(rec(map_ver="")), cho(ASVJ))
        assert with_pred(own, OWL_VERSION_INFO) == [f'<{cho(ASVJ)}> <{OWL_VERSION_INFO}> "23" <{GRAPH_PROV}> .']
        assert not with_pred(own, PROV_ATTRIBUTED) and not with_pred(own, DCTERMS_IS_PART_OF)


class TestSourceRecord:
    @pytest.mark.parametrize("href, counted", [("", 0), ("no iri", 1), ("/items/A B/source/record", 1)])
    def test_t5_no_or_failing_href_gives_no_source_record(self, href: str, counted: int) -> None:
        counters: Counter[str] = Counter()
        lines = emit(rec(href=href), {}, counters)
        assert not [line for line in lines if f"<{API}" in line]
        assert not with_pred(with_subject(lines, cho(ASVJ)), PROV_DERIVED)
        assert counters["prov_iri_skipped_href"] == counted

    @pytest.mark.parametrize("rtype, written", [
        (LIDO, True), ("urn:isbn:1-931666-22-9", True), ("index.meta", False), ("", False)])
    def test_t6a_conforms_to_only_with_an_iri(self, rtype: str, written: bool) -> None:
        conforms = with_pred(emit(rec(rtype=rtype)), DCTERMS_CONFORMS_TO)
        assert conforms == ([f"<{src_iri()}> <{DCTERMS_CONFORMS_TO}> <{rtype}> <{GRAPH_PROV}> ."] if written else [])

    @pytest.mark.parametrize("order", list(itertools.permutations(["", LIDO, LIDO])))
    def test_t6b_one_conforms_to_per_value_in_every_order(self, order: tuple[str, ...]) -> None:
        href = f"/items/{ITEM}/source/record"
        records = [rec(f"ITEM{i}" + "X" * 28, rtype=t, href=href) for i, t in enumerate(order)]
        lines = single_process(records)
        assert with_pred(lines, DCTERMS_CONFORMS_TO) == [
            f"<{src_iri()}> <{DCTERMS_CONFORMS_TO}> <{LIDO}> <{GRAPH_PROV}> ."]

    def test_t7_duplicate_binary_lines_once_within_a_record(self) -> None:
        binaries = Counter(spo(line)[1] for line in emit(ASVJ) if is_binary(line))
        assert binaries == Counter({"<http://purl.org/dc/elements/1.1/identifier>": 2,
                                    "<http://purl.org/dc/terms/source>": 2,
                                    "<http://purl.org/dc/elements/1.1/title>": 1,
                                    "<http://purl.org/dc/elements/1.1/description>": 1,
                                    "<http://purl.org/dc/terms/rights>": 1})


class TestSharedOnce:
    def test_t8_shared_lines_only_in_the_first_output(self) -> None:
        href = f"/items/{ITEM}/source/record"
        first, second = rec(), rec("SECOND" + "X" * 26, href=href)
        emitted: dict[str, str] = {}
        out1, out2 = emit(first, emitted), emit(second, emitted)
        assert all(is_cho(line) or is_binary(line) for line in out2)
        assert with_subject(out2, cho(second)) and [line for line in out2 if is_binary(line)]
        shared1 = [line for line in out1 if not is_cho(line) and not is_binary(line)]
        assert len(shared1) == 29   # Dataset 6, XSLT 4, DDB 3, provider 7, edm-set 4, source record 3, graph 2

    def test_t8b_one_source_record_two_datasets(self) -> None:
        href = f"/items/{ITEM}/source/record"
        counters: Counter[str] = Counter()
        lines = single_process([rec(dataset="A"), rec("SECOND" + "X" * 26, dataset="B", href=href)], counters)
        src = with_subject(lines, src_iri())
        assert len(with_pred(src, RDF_TYPE)) == 1
        assert sorted(spo(line)[2] for line in with_pred(src, DCTERMS_IS_PART_OF)) == [
            "<urn:ddbedm:dataset:A>", "<urn:ddbedm:dataset:B>"]
        assert counters["prov_source_multi_dataset"] == 1

    def test_t9a_one_set_per_revision(self) -> None:
        lines = single_process([rec(), rec("SECOND" + "X" * 26, revision="24")])
        sets = {spo(line)[0] for line in lines if line.startswith("<urn:ddbedm:edm-set:")}
        assert sets == {f"<urn:ddbedm:edm-set:{DS}:lido:6.8:23>", f"<urn:ddbedm:edm-set:{DS}:lido:6.8:24>"}
        assert {spo(line)[0] for line in lines if line.startswith("<urn:ddbedm:xslt:")} == {
            "<urn:ddbedm:xslt:lido:6.8>"}

    @pytest.mark.parametrize("first_empty", [True, False])
    def test_t9b_one_set_per_schema_whatever_the_order(self, first_empty: bool) -> None:
        pair = [rec("EMPTY" + "X" * 27, rtype=""), rec()]
        lines = single_process(pair if first_empty else pair[::-1])
        attributed = {spo(line)[0]: spo(line)[2] for line in with_pred(lines, PROV_ATTRIBUTED)
                      if line.startswith("<urn:ddbedm:edm-set:")}
        assert attributed == {f"<urn:ddbedm:edm-set:{DS}:lido:6.8:23>": "<urn:ddbedm:xslt:lido:6.8>",
                              f"<urn:ddbedm:edm-set:{DS}:unknown:6.8:23>": "<urn:ddbedm:xslt:unknown:6.8>"}

    def test_t10a_xslt_from_the_token_table(self) -> None:
        xslt = with_subject(emit(ASVJ), "urn:ddbedm:xslt:lido:6.8")
        assert f'<{RDFS_LABEL}> "DDB XSLT LIDO 6.8"' in "".join(xslt)
        assert f'<{OWL_VERSION_INFO}> "6.8"' in "".join(xslt)
        assert len(xslt) == 4

    def test_t10b_empty_type_gives_the_unknown_xslt(self) -> None:
        xslt = with_subject(emit(rec(rtype="")), "urn:ddbedm:xslt:unknown:6.8")
        assert f'<{RDFS_LABEL}> "DDB XSLT, schema unknown, 6.8"' in "".join(xslt)

    def test_t11_iri_segments_sanitized_literals_kept(self) -> None:
        lines = emit(rec(revision="2 3"))
        set_iri = f"urn:ddbedm:edm-set:{DS}:lido:6.8:2%203"
        assert with_pred(with_subject(lines, set_iri), OWL_VERSION_INFO) == [
            f'<{set_iri}> <{OWL_VERSION_INFO}> "2 3" <{GRAPH_PROV}> .']


VARIANTS = [
    ASVJ, rec(ref="OTHERITEM000000000000000000000000"), rec(map_ver="", revision=""), rec(revision=""),
    rec(map_ver=""), rec(href=""), rec(href="no iri"), rec(href="/items/A B/source/record"),
    rec(rtype="urn:isbn:1-931666-22-9"), rec(rtype="index.meta"), rec(rtype=""), rec(revision="2 3"),
    rec(dataset="ds 1", provider={"provider-ddb-id": "p 1"}),
    rec(provider={"provider-uri": "www.x.de"}), rec(provider={"provider-uri": "http://x y"}),
    rec(binaries={"binary": [{"ref": "r", "kind": "CC0", "local_pathname": "img/1.jpg"}]}),
]


class TestIriChecks:
    def test_t12_no_iri_term_is_relative_or_unsafe(self) -> None:
        for r in VARIANTS:
            assert bad_terms(emit(r)) == [], r["source"]["description"]["record"]

    def test_t12_parallel_output_has_no_bad_term(self, tmp_path: Path) -> None:
        records = [copy.deepcopy(r) for r in VARIANTS]
        for i, r in enumerate(records):
            r["properties"]["item-id"] = f"V{i:02d}" + "X" * 29
        shared, workers = parallel(records, tmp_path)
        assert bad_terms(shared + [line for w in workers for line in w]) == []

    def test_t12a_dataset_type_only_with_an_iri(self, tmp_path: Path) -> None:
        lines = emit(rec(rtype="index.meta"))
        ds = with_subject(lines, f"urn:ddbedm:dataset:{DS}")
        assert not with_pred(ds, DCTERMS_TYPE) and len(ds) == 5
        shared, _ = parallel([rec(rtype="index.meta")], tmp_path)
        assert not with_pred(shared, DCTERMS_TYPE)
        import duckdb
        conn = duckdb.connect(str(tmp_path / "prov.duckdb"), read_only=True)
        assert conn.execute("SELECT count(*) FROM prov_facts WHERE kind = 'ds_type'").fetchone() == (0,)
        conn.close()

    @pytest.mark.parametrize("order", [0, 1, 2])
    def test_t12b_dataset_type_once_whatever_the_order(self, order: int, tmp_path: Path) -> None:
        records = [rec("EMPTYA" + "X" * 26, rtype=""), rec(), rec("EMPTYB" + "X" * 26, rtype="")]
        records = records[order:] + records[:order]
        expected = [f"<urn:ddbedm:dataset:{DS}> <{DCTERMS_TYPE}> <{LIDO}> <{GRAPH_PROV}> ."]
        assert with_pred(single_process(records), DCTERMS_TYPE) == expected
        shared, workers = parallel(records, tmp_path)
        assert with_pred(shared + [line for w in workers for line in w], DCTERMS_TYPE) == expected

    def test_t12b_two_types_give_two_lines(self, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
        records = [rec(), rec("METS" + "X" * 28, rtype=METS)]
        counters: Counter[str] = Counter()
        assert len(with_pred(single_process(records, counters), DCTERMS_TYPE)) == 2
        assert counters["prov_dataset_multi_type"] == 1
        with caplog.at_level(logging.INFO, logger="transform.prescan"):
            shared, _ = parallel(records, tmp_path)
        assert len(with_pred(shared, DCTERMS_TYPE)) == 2
        assert "prov_dataset_multi_type 1" in caplog.text

    @pytest.mark.parametrize("provider_uri", ["www.x.de", "http://x y"])
    def test_t12c_provider_uri_checked_in_both_writers(self, provider_uri: str, tmp_path: Path,
                                                        caplog: pytest.LogCaptureFixture) -> None:
        counters: Counter[str] = Counter()
        lines = emit(rec(provider={"provider-uri": provider_uri}), None, counters)
        assert not with_pred(lines, "https://schema.org/url")
        assert counters["prov_iri_skipped_provider_uri"] == 1
        assert len(lines) == len(emit(ASVJ)) - 1
        with caplog.at_level(logging.WARNING, logger="transform.prescan"):
            shared, _ = parallel([rec(provider={"provider-uri": provider_uri})], tmp_path)
        assert not with_pred(shared, "https://schema.org/url")
        assert "prov_iri_skipped_provider_uri 1" in caplog.text

    def test_t12c_rights_and_local_pathname_checked(self) -> None:
        counters: Counter[str] = Counter()
        lines = emit(rec(binaries={"binary": [{"ref": "r", "kind": "CC0", "local_pathname": "img/1.jpg"}]}),
                     None, counters)
        assert [spo(line)[1] for line in lines if is_binary(line)] == ["<http://purl.org/dc/elements/1.1/identifier>"]
        assert counters["prov_iri_skipped_rights"] == 1 and counters["prov_iri_skipped_local_pathname"] == 1

    def test_t12d_urn_segments_sanitized_literals_raw(self, tmp_path: Path) -> None:
        r = rec(dataset="ds 1", provider={"provider-ddb-id": "p 1"})
        for lines in (emit(r), parallel([r], tmp_path)[0]):
            assert with_pred(with_subject(lines, "urn:ddbedm:dataset:ds%201"), "http://purl.org/dc/terms/identifier") \
                == [f'<urn:ddbedm:dataset:ds%201> <http://purl.org/dc/terms/identifier> "ds 1" <{GRAPH_PROV}> .']
            assert with_subject(lines, "urn:ddbedm:provider:p%201")
            assert "<urn:ddbedm:edm-set:ds%201:lido:6.8:23>" in "".join(lines)


class TestEmitterModes:
    def test_facts_out_and_skip_facts_exclude_each_other(self) -> None:
        with pytest.raises(ValueError):
            emit(ASVJ, {}, facts_out=[], skip_facts=True)

    def test_facts_out_gives_rows_not_lines(self) -> None:
        facts: list[tuple[str, str, str]] = []
        emitted: dict[str, str] = {}
        lines = emit(ASVJ, emitted, facts_out=facts)
        assert sorted(facts) == sorted([
            (src_iri(), "src_type", ""), (src_iri(), "src_part", f"urn:ddbedm:dataset:{DS}"),
            (src_iri(), "src_conforms", LIDO), (f"urn:ddbedm:dataset:{DS}", "ds_type", LIDO)])
        assert not [line for line in lines if spo(line)[0] == f"<{src_iri()}>" and not is_binary(line)]
        assert not with_pred(lines, DCTERMS_TYPE)
        assert not [k for k in emitted if "#" in k or k.startswith(API)]

    def test_new_keys_receive_the_shared_node_keys(self) -> None:
        new_keys: list[str] = []
        emitted: dict[str, str] = {}
        emit(ASVJ, emitted, facts_out=[], new_keys=new_keys)
        assert sorted(new_keys) == sorted(emitted)
        assert set(emitted.values()) == {"prov_graph", "prov_dataset", "prov_xslt", "prov_edm_set", "prov_ddb",
                                         "prov_provider"}
        again: list[str] = []
        emit(ASVJ, emitted, facts_out=[], new_keys=again)
        assert again == []

    def test_unknown_source_type_raises_with_value_and_path(self) -> None:
        with pytest.raises(UnknownSourceTypeError, match=r"http://example\.org/x.*ddb-source-schema-tokens\.csv"):
            emit(rec(rtype="http://example.org/x"))


class TestSchemaTokenTable:
    def test_table_has_every_source_type_of_the_corpus(self) -> None:
        # the ten values of mapping_version_by_source_type_20261129.csv, empty included
        corpus = {LIDO, METS, "http://www.loc.gov/MARC21/slim/", "urn:isbn:1-931666-22-9",
                  "http://purl.org/dc/elements/1.1/", "http://www.europeana.eu/schemas/edm/",
                  "http://www.filmstandards.org/schemas/OAI/2.0/oai_dif/", "http://www.rjm.de/denkxweb/denkxml/",
                  "index.meta", ""}
        assert set(TOKENS.rows) == corpus
        assert TOKENS.rows[""] == ("unknown", "DDB XSLT, schema unknown,")

    @pytest.mark.parametrize("body, message", [
        ("type,token\nx,y\n", "columns"),
        ("type,token,label\n,unknown,L\nhttp://a/,Bad,L\n", "token"),
        ("type,token,label\n,unknown,L\nhttp://a/,a,\n", "empty label"),
        ("type,token,label\n,unknown,L\nhttp://a/,a,L\nhttp://a/,b,L\n", "duplicate type"),
        ("type,token,label\n,unknown,L\nhttp://a/,a,L\nhttp://b/,a,L\n", "duplicate token"),
        ("type,token,label\nhttp://a/,a,L\n", "empty type"),
        ("type,token,label\n,unknown,L\nhttp://a b/,a,L\n", "blank"),
    ])
    def test_malformed_table_fails_fast(self, tmp_path: Path, body: str, message: str) -> None:
        path = tmp_path / "t.csv"
        path.write_text(body, encoding="utf-8")
        with pytest.raises(ValueError, match=message):
            load_schema_tokens(path)

    def test_missing_table_fails_fast(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="not found"):
            load_schema_tokens(tmp_path / "none.csv")


# ── T13–T20: prescan, regen, worker, run script ────────────────────────────────

FIXTURE_SET = [
    rec(), rec("EMPTY" + "X" * 27, rtype="", href=f"/items/{ITEM}/source/record"),   # mixed set, shared href
    rec("REV24" + "X" * 27, revision="2 3"),
    rec("DSB" + "X" * 29, dataset="B", href=f"/items/{ITEM}/source/record"),          # href with two datasets
    rec("METS" + "X" * 28, rtype=METS, dataset="C"),
]


class TestPrescanDb:
    def test_t13_prov_duckdb_holds_types_raw_values_and_facts(self, tmp_path: Path) -> None:
        import duckdb
        db = tmp_path / "prov.duckdb"
        prescan_db(FIXTURE_SET, db)
        conn = duckdb.connect(str(db), read_only=True)
        types = Counter(r[0] for r in conn.execute("SELECT entity_type FROM prov_entities").fetchall())
        assert types["prov_edm_set"] == 5 and types["prov_graph"] == 1 and types["prov_xslt"] == 3
        set_row = conn.execute("SELECT dataset_uri, xslt_uri, revision FROM prov_entities "
                               f"WHERE uri = 'urn:ddbedm:edm-set:{DS}:lido:6.8:2%203'").fetchone()
        assert set_row == (f"urn:ddbedm:dataset:{DS}", "urn:ddbedm:xslt:lido:6.8", "2 3")
        assert conn.execute("SELECT version, label FROM prov_entities WHERE uri = 'urn:ddbedm:xslt:lido:6.8'"
                            ).fetchone() == ("6.8", "DDB XSLT LIDO")
        kinds = Counter(r[0] for r in conn.execute("SELECT kind FROM prov_facts").fetchall())
        assert set(kinds) == {"src_type", "src_part", "src_conforms", "ds_type"}
        assert conn.execute("SELECT count(*) FROM prov_entities WHERE uri LIKE '%#%' OR uri LIKE 'https://api%'"
                            ).fetchone() == (0,)
        ds_type = conn.execute("SELECT subject_uri, value, count(*) FROM prov_facts WHERE kind = 'ds_type' "
                               "GROUP BY ALL").fetchall()
        assert all(n == 1 for _s, _v, n in ds_type) and len(ds_type) == 3
        conn.close()
        out = tmp_path / "shared.nq"
        regenerate_prov_nq(db, out)
        assert f'<urn:ddbedm:edm-set:{DS}:lido:6.8:2%203> <{OWL_VERSION_INFO}> "2 3"' in out.read_text()

    @pytest.mark.parametrize("flush", [1, 2])
    def test_t13_every_fact_row_arrives_with_small_flushes(self, flush: int, tmp_path: Path,
                                                           monkeypatch: pytest.MonkeyPatch) -> None:
        import duckdb

        def facts(db: Path) -> set[tuple[str, str, str]]:
            conn = duckdb.connect(str(db), read_only=True)
            rows = set(conn.execute("SELECT subject_uri, kind, value FROM prov_facts").fetchall())
            conn.close()
            return rows

        prescan_db(FIXTURE_SET, tmp_path / "big.duckdb")
        monkeypatch.setattr(prescan, "FACTS_FLUSH", flush)
        prescan_db(FIXTURE_SET, tmp_path / "small.duckdb")
        assert facts(tmp_path / "small.duckdb") == facts(tmp_path / "big.duckdb")

    def test_t13_prescan_twice_gives_the_same_regen_output(self, tmp_path: Path) -> None:
        db = tmp_path / "prov.duckdb"
        prescan_db(FIXTURE_SET, db)
        regenerate_prov_nq(db, tmp_path / "a.nq")
        prescan_db(FIXTURE_SET, db)
        regenerate_prov_nq(db, tmp_path / "b.nq")
        # the facts come from a SELECT DISTINCT, which keeps no order: the same lines, compared sorted
        assert sorted((tmp_path / "a.nq").read_text().splitlines()) == sorted(
            (tmp_path / "b.nq").read_text().splitlines())

    def test_t14_regen_writes_the_shared_lines_of_the_single_process_run(self, tmp_path: Path) -> None:
        shared, _ = parallel(FIXTURE_SET, tmp_path)
        single = [line for line in single_process(FIXTURE_SET) if not is_cho(line) and not is_binary(line)]
        assert sorted(shared) == sorted(set(single)) and len(single) == len(set(single))

    def test_t15_parallel_equals_single_process(self, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(logging.INFO, logger="transform.prescan"):
            shared, workers = parallel(FIXTURE_SET, tmp_path)
        merged = shared + [line for w in workers for line in w]
        assert set(merged) == set(single_process(FIXTURE_SET))
        for w in workers:
            assert all(is_cho(line) or is_binary(line) for line in w)
        assert "prov_source_multi_dataset 1" in caplog.text
        assert len(with_pred(merged, DCTERMS_TYPE)) == len(set(with_pred(merged, DCTERMS_TYPE)))

    def test_t15_transform_record_with_skip_prov_facts_adds_no_fact_key(self, tmp_path: Path) -> None:
        import duckdb
        db = tmp_path / "prov.duckdb"
        prescan_db(FIXTURE_SET, db)
        conn = duckdb.connect(str(db), read_only=True)
        emitted = dict(conn.execute("SELECT uri, entity_type FROM prov_entities").fetchall())
        conn.close()
        from transform.loaders import (
            load_audio_type2class,
            load_class_prop_alignment,
            load_htype_map,
            load_lido_event_types,
            load_mediatype_class,
        )
        configs = (load_mediatype_class(CONFIG_DIR / "lookup_mediatype_class.csv"),
                   load_htype_map(CONFIG_DIR / "lookup_htype_doco_rico.csv"),
                   load_audio_type2class(CONFIG_DIR / "audio_type2class.json"),
                   load_class_prop_alignment(CONFIG_DIR / "lookup_class_prop_alignment.csv"),
                   load_lido_event_types(CONFIG_DIR / "lido_event_types.csv"))
        for r in FIXTURE_SET:
            streams, *_ = transform_record(r, None, *configs, emitted_entities=emitted, tokens=TOKENS,
                                           skip_prov_facts=True)
            assert not [line for line in streams["prov"] if spo(line)[0].startswith(f"<{API}")
                        and not is_binary(line)]
        assert not [k for k in emitted if k.startswith(API) or "#isPartOf" in k or "#conformsTo#" in k
                    or "#type" in k]

    def test_t15b_regen_streams_the_facts(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        import duckdb
        db = tmp_path / "prov.duckdb"
        init_prov_db(db)
        conn = duckdb.connect(str(db))
        conn.execute("INSERT INTO prov_entities (uri, entity_type) VALUES ('urn:gemea:prov:graph-level', 'prov_graph')")
        conn.execute(f"INSERT INTO prov_facts SELECT '{API}items/' || i || '/source/record', 'src_type', '' "
                     "FROM range(100000) t(i)")
        conn.close()
        regenerate_prov_nq(db, tmp_path / "default.nq")

        sizes: list[int] = []
        real_connect = duckdb.connect

        class Cursor:
            def __init__(self, inner: Any) -> None:
                self.inner = inner

            def fetchmany(self, n: int) -> Any:
                rows = self.inner.fetchmany(n)
                sizes.append(len(rows))
                return rows

            def fetchall(self) -> Any:
                raise AssertionError("fetchall on the facts query")

        class Conn:
            def __init__(self, inner: Any) -> None:
                self.inner = inner

            def execute(self, sql: str, *args: Any) -> Any:
                result = self.inner.execute(sql, *args)
                return Cursor(result) if sql.startswith("SELECT DISTINCT subject_uri") else result

            def close(self) -> None:
                self.inner.close()

        monkeypatch.setattr(duckdb, "connect", lambda *a, **k: Conn(real_connect(*a, **k)))
        regenerate_prov_nq(db, tmp_path / "chunked.nq", chunk_size=1000)
        assert sizes and max(sizes) <= 1000 and sum(sizes) == 100_000
        assert sorted((tmp_path / "chunked.nq").read_text().splitlines()) == sorted(
            (tmp_path / "default.nq").read_text().splitlines())


class TestStaleDb:
    @staticmethod
    def _old_schema(db: Path) -> None:
        import duckdb
        conn = duckdb.connect(str(db))
        conn.execute("CREATE TABLE prov_entities (uri VARCHAR PRIMARY KEY, entity_type VARCHAR NOT NULL, "
                     "label VARCHAR DEFAULT '', rec_type VARCHAR DEFAULT '')")
        conn.execute("INSERT INTO prov_entities (uri, entity_type) VALUES ('urn:ddbedm:xslt:6.8', 'prov_xslt')")
        conn.close()

    @staticmethod
    def _new_schema(db: Path, *, xslt: str = "", graph: bool = True, facts: bool = True) -> None:
        import duckdb
        init_prov_db(db)
        conn = duckdb.connect(str(db))
        if xslt:
            conn.execute("INSERT INTO prov_entities (uri, entity_type) VALUES (?, 'prov_xslt')", [xslt])
        if graph:
            conn.execute("INSERT INTO prov_entities (uri, entity_type) VALUES ('urn:gemea:prov:graph-level', "
                         "'prov_graph')")
        if not facts:
            conn.execute("DROP TABLE prov_facts")
        conn.close()

    @pytest.mark.parametrize("kind", ["old_columns", "old_xslt", "no_facts"])
    def test_t16a_prescan_refuses_an_old_db(self, kind: str, tmp_path: Path) -> None:
        db = tmp_path / "prov.duckdb"
        if kind == "old_columns":
            self._old_schema(db)
        else:
            self._new_schema(db, xslt="urn:ddbedm:xslt:6.8" if kind == "old_xslt" else "",
                             facts=kind != "no_facts")
        with pytest.raises(StaleProvDbError, match=STALE_MSG):
            init_prov_db(db)
        sqlite_db = tmp_path / "s.sqlite"
        make_sqlite(sqlite_db, [ASVJ])
        proc = run_prescan(tmp_path, sqlite_db, db)
        _out, err = proc.communicate(timeout=120)
        assert proc.returncode == 1
        assert f"ERROR: --prov-db {db} {STALE_MSG}" in err

    @pytest.mark.parametrize("kind", ["old_xslt", "no_graph"])
    def test_t16b_regen_and_worker_refuse_it(self, kind: str, tmp_path: Path) -> None:
        db = tmp_path / "prov.duckdb"
        self._new_schema(db, xslt="urn:ddbedm:xslt:6.8" if kind == "old_xslt" else "", graph=kind != "no_graph")
        with pytest.raises(StaleProvDbError, match=STALE_MSG):
            regenerate_prov_nq(db, tmp_path / "out.nq")
        run = run_worker(tmp_path, [ASVJ], "--prov-db", str(db))
        assert run.returncode == 1
        assert f"ERROR: --prov-db {db} {STALE_MSG}" in run.stderr

    def test_t16c_two_prescans_on_a_missing_file(self, tmp_path: Path) -> None:
        """Draft 39 amendment 1 (§G.4 test 5): the two processes also share one concept and one agent DB."""
        db = tmp_path / "prov.duckdb"
        shared_agent, shared_concept = "http://d-nb.info/gnd/118540238", "http://example.org/concept/shared"
        dbs = []
        for tag, item in (("a", "AAAA" + "X" * 28), ("b", "BBBB" + "X" * 28)):
            sqlite_db = tmp_path / f"{tag}.sqlite"
            r = rec(item)
            r["edm"]["RDF"]["ProvidedCHO"]["creator"] = [
                {"resource": shared_agent, "$": f"Goethe {tag}"},
                {"resource": f"http://d-nb.info/gnd/{tag}1", "$": f"Own {tag}"}]
            r["edm"]["RDF"]["ProvidedCHO"]["dcSubject"] = [
                {"resource": shared_concept}, {"resource": f"http://example.org/concept/{tag}"}]
            make_sqlite(sqlite_db, [r])
            dbs.append((tag, sqlite_db))
        procs = [run_prescan(tmp_path, sqlite_db, db, tag, labels_tag="shared") for tag, sqlite_db in dbs]
        for proc in procs:
            _out, err = proc.communicate(timeout=120)
            assert proc.returncode == 0, err
        import duckdb
        conn = duckdb.connect(str(db), read_only=True)
        subjects = {r[0] for r in conn.execute("SELECT subject_uri FROM prov_facts WHERE kind = 'src_type'").fetchall()}
        conn.close()
        assert subjects == {src_iri("AAAA" + "X" * 28), src_iri("BBBB" + "X" * 28)}
        conn = duckdb.connect(str(tmp_path / "shared-agents.duckdb"), read_only=True)
        agents = dict(conn.execute("SELECT uri, label FROM agent_labels").fetchall())
        conn.close()
        assert {shared_agent, "http://d-nb.info/gnd/a1", "http://d-nb.info/gnd/b1"} <= set(agents)
        assert agents[shared_agent] in {"Goethe a", "Goethe b"}   # one of the two labels, the first writer's
        conn = duckdb.connect(str(tmp_path / "shared-concepts.duckdb"), read_only=True)
        concepts = {r[0] for r in conn.execute("SELECT uri FROM concept_labels").fetchall()}
        conn.close()
        assert {shared_concept, "http://example.org/concept/a", "http://example.org/concept/b"} <= concepts


class TestStops:
    def test_t17_prescan_exits_on_an_unknown_source_type(self, tmp_path: Path) -> None:
        sqlite_db = tmp_path / "s.sqlite"
        make_sqlite(sqlite_db, [rec(rtype="http://example.org/x")])
        proc = run_prescan(tmp_path, sqlite_db, tmp_path / "prov.duckdb")
        _out, err = proc.communicate(timeout=120)
        assert proc.returncode == 1
        assert "http://example.org/x" in err and "ddb-source-schema-tokens.csv" in err

    def test_t17_single_process_run_exits_at_that_record(self, tmp_path: Path) -> None:
        run = run_worker(tmp_path, [ASVJ, rec("BAD" + "X" * 29, rtype="http://example.org/x"), ASVJ])
        assert run.returncode == 1
        assert "http://example.org/x" in run.stderr and "ddb-source-schema-tokens.csv" in run.stderr

    def test_t17_run_script_stops_before_phase_05(self, tmp_path: Path) -> None:
        root = tmp_path / "gemea"
        run_dir = root / "scripts" / "transform" / "run"
        run_dir.mkdir(parents=True)
        script = run_dir / "run_gemea_transform.sh"
        script.write_text((SCRIPTS / "transform" / "run" / "run_gemea_transform.sh").read_text())
        calls = tmp_path / "calls.log"
        stub = root / ".venv" / "bin" / "python3"
        stub.parent.mkdir(parents=True)
        stub.write_text("#!/bin/bash\n"
                        f'echo "$*" >> "{calls}"\n'
                        'if [[ "$2" == "transform.prescan" && "$3" != "regen" ]]; then\n'
                        '  [[ "$*" == *s4.sqlite* ]] && exit 1\n'
                        "fi\nexit 0\n")
        stub.chmod(0o755)
        sqlite_dir = tmp_path / "sqlite"
        sqlite_dir.mkdir()
        for n in range(1, 8):
            (sqlite_dir / f"s{n}.sqlite").write_text("")
        env = {"PATH": "/usr/bin:/bin", "SQLITE_DIR": str(sqlite_dir), "EXPORT_DIR": str(tmp_path / "export"),
               "OUT_BASE": str(tmp_path / "out")}
        run = subprocess.run(["/bin/bash", str(script), "--new"], env=env, capture_output=True, text=True,
                             check=False, timeout=60)
        assert run.returncode == 1, run.stdout + run.stderr
        assert "prescan failed for s4" in run.stderr
        logged = calls.read_text()
        assert logged.count("transform.prescan --db") == 7
        assert "regen" not in logged and "-m transform " not in logged + " "


class TestUnreadableProvDb:
    def test_t18_corrupt_file_stops_the_worker(self, tmp_path: Path) -> None:
        db = tmp_path / "prov.duckdb"
        db.write_bytes(b"not a duckdb file")
        run = run_worker(tmp_path, [ASVJ], "--prov-db", str(db))
        assert run.returncode == 1
        assert f"ERROR: --prov-db {db} unreadable (" in run.stderr
        assert "rerun phase 0 or fix the path" in run.stderr

    def test_t18_missing_duckdb_module_stops_the_worker(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                         capsys: pytest.CaptureFixture[str]) -> None:
        from transform.__main__ import _load_prov_entities
        monkeypatch.setitem(sys.modules, "duckdb", None)
        with pytest.raises(SystemExit) as exc:
            _load_prov_entities(tmp_path / "prov.duckdb")
        assert exc.value.code == 1
        assert "unreadable (" in capsys.readouterr().err

    def test_t18_no_flag_runs_and_writes_shared_nodes(self, tmp_path: Path) -> None:
        run = run_worker(tmp_path, [ASVJ])
        assert run.returncode == 0, run.stderr
        nq = (tmp_path / "out" / "in.nq").read_text(encoding="utf-8")
        assert "<urn:ddbedm:xslt:lido:6.8>" in nq and f"<{GRAPH_DDBEDM}> <{DCTERMS_SUBJECT}>" in nq

    def test_worker_with_prov_db_writes_no_shared_line(self, tmp_path: Path) -> None:
        db = tmp_path / "prov.duckdb"
        prescan_db([ASVJ], db)
        run = run_worker(tmp_path, [ASVJ], "--prov-db", str(db), "--stats", "dispatch")
        assert run.returncode == 0, run.stderr
        prov = [line for line in (tmp_path / "out" / "in.nq").read_text(encoding="utf-8").splitlines()
                if line.endswith(f"<{GRAPH_PROV}> .")]
        assert prov and all(is_cho(line) or is_binary(line) for line in prov)
        stats = json.loads((tmp_path / "out" / "in-stats.json").read_text())
        assert stats["dispatch"]["prov_iri_skipped_href"] == 0


class TestOtherGraphs:
    @pytest.mark.parametrize("name", ["multi_uri", "br_tag", "bare_id"])
    def test_t19_ddbedm_and_mocho_unchanged(self, name: str) -> None:
        """The fixture .nq files hold the 8a05a75 output for graph/ddbedm and graph/mocho (draft 39 check)."""
        from transform.loaders import (
            load_audio_type2class,
            load_class_prop_alignment,
            load_htype_map,
            load_lido_event_types,
            load_mediatype_class,
            load_speech_subject_terms,
        )
        record = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
        streams, *_ = transform_record(
            record, None, load_mediatype_class(CONFIG_DIR / "lookup_mediatype_class.csv"),
            load_htype_map(CONFIG_DIR / "lookup_htype_doco_rico.csv"),
            load_audio_type2class(CONFIG_DIR / "audio_type2class.json"),
            load_class_prop_alignment(CONFIG_DIR / "lookup_class_prop_alignment.csv"),
            load_lido_event_types(CONFIG_DIR / "lido_event_types.csv"),
            speech_terms=load_speech_subject_terms(CONFIG_DIR / "audio_type2class.json"))
        produced = [line for graph, lines in streams.items() if graph != "prov" for line in lines]
        stored = [line for line in (FIXTURES / f"{name}.nq").read_text(encoding="utf-8").splitlines()
                  if not line.endswith(f"<{GRAPH_PROV}> .")]
        assert produced == stored

    def test_t20_only_dcterms_subject_is_the_graph_level_line(self, tmp_path: Path) -> None:
        records = [ASVJ] + [json.loads((FIXTURES / f"{n}.json").read_text(encoding="utf-8"))
                            for n in ("multi_uri", "br_tag", "bare_id")]
        run = run_worker(tmp_path, records)
        assert run.returncode == 0, run.stderr
        subject = [line for line in (tmp_path / "out" / "in.nq").read_text(encoding="utf-8").splitlines()
                   if line.endswith(f"<{GRAPH_PROV}> .") and f" <{DCTERMS_SUBJECT}> " in line]
        assert subject == [f"<{GRAPH_DDBEDM}> <{DCTERMS_SUBJECT}> <https://d-nb.info/gnd/4033560-4> <{GRAPH_PROV}> ."]

    def test_graph_level_lines_once_per_run(self, tmp_path: Path) -> None:
        lines = single_process(FIXTURE_SET)
        assert with_pred(lines, f"{PROV_DERIVED}") and len(
            [line for line in lines if line.startswith(f"<{GRAPH_MOCHO}> ")]) == 1


def test_production_callers_pass_tokens() -> None:
    """Every production call of emit_prov_triples and transform_record passes the token table (draft 39 §B.1)."""
    import ast
    for path, func in ((SCRIPTS / "transform" / "transform.py", "emit_prov_triples"),
                       (SCRIPTS / "transform" / "prescan.py", "emit_prov_triples"),
                       (SCRIPTS / "py" / "prov_line_profile.py", "emit_prov_triples"),
                       (SCRIPTS / "transform" / "__main__.py", "transform_record")):
        calls = [n for n in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
                 if isinstance(n, ast.Call) and getattr(n.func, "id", None) == func]
        assert calls, path
        assert all(any(k.arg == "tokens" for k in c.keywords) for c in calls), path
