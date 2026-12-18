"""
Purpose:    Pass 1 of the two-pass GeMeA transform.
            Scans one sector SQLite file to:
              1. Write the graph/prov shared nodes (dataset, XSLT, edm-set, DDB, provider, graph-level lines)
                 with their stored columns → prov.duckdb (prov_entities table)
              2. Write the graph/prov shared facts (source-record type, isPartOf, conformsTo; Dataset
                 dcterms:type) in batches → prov.duckdb (prov_facts table; draft 39 rule 8)
              3. Collect authority URIs from dcType / dc_subject → concept_labels.duckdb
              4. Collect agent URIs from creator/contributor/publisher → agent_labels.duckdb
              5. Write a per-sector Parquet metadata file
            All shared-DB writes are protected by fcntl.flock so sectors can run in
            parallel without concurrent writers.
            Subcommand regen (phase 0.5) writes prov-shared.nq from prov.duckdb.
Usage:      python -m transform.prescan
                --db <sector>.sqlite
                --prov-db prov.duckdb
                --concept-labels-db concept_labels.duckdb
                --agent-labels-db agent_labels.duckdb
                --lido lido_event_types.csv
                --parquet-out <stem>_meta.parquet
                [--schema-tokens ddb-source-schema-tokens.csv]
            python -m transform.prescan regen --prov-db prov.duckdb --prov-out prov-shared.nq
Inputs:     <sector>.sqlite          — table objs, column bufgz (gzip-compressed cortex JSON)
            prov.duckdb              — shared; created if absent; one from a prescan before draft 39 is refused
            concept_labels.duckdb    — shared; created if absent
            agent_labels.duckdb      — shared; created if absent
            lido_event_types.csv     — resource → label mapping
            ddb-source-schema-tokens.csv — source schema → token, label prefix (data/reference/)
Outputs:    <stem>_meta.parquet      — per-sector ProvidedCHO metadata
            prov.duckdb              — updated prov_entities and prov_facts tables
            concept_labels.duckdb    — updated concept_labels table
            agent_labels.duckdb      — updated agent_labels table
            prov-shared.nq           — regen only: N-Quads of the shared nodes and facts (overwritten)
            Exit 1: a source type not in the token table, a malformed token table, or a stale prov.duckdb.
Deps:       stdlib + duckdb + pyarrow
Assumes:    SQLite has objs(uid VARCHAR, bufgz BLOB); JSON follows DDB EDM cortex format.
"""
from __future__ import annotations

import argparse
import csv
import fcntl
import gzip
import json
import logging
import re
import sqlite3
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from .constants import (
    DCAT_DATASET,
    DCTERMS_ID,
    DDB_ITEM_BASE,
    DEFAULT_SCHEMA_TOKENS,
    FOAF_NAME,
    FOAF_ORG,
    GRAPH_PROV,
    LIDO_CREATED,
    LIDO_ISSUED,
    PROV_AGENT,
    PROV_ATTRIBUTED,
    PROV_ENTITY,
    RDF_TYPE,
    RDFS_LABEL,
    SCHEMA_URL,
)
from .emitters import (
    ProvFact,
    ProvValues,
    edm_set_lines,
    emit_prov_triples,
    prov_fact_line,
    prov_graph_level_lines,
    prov_values,
    xslt_lines,
)
from .loaders import load_schema_tokens
from .utils import (
    SchemaTokens,
    UnknownSourceTypeError,
    _escape_literal,
    coerce_list,
    is_safe_absolute_iri,
    normalize_date,
)

# ---------------------------------------------------------------------------
# Parquet schema
# ---------------------------------------------------------------------------

AGENT_STRUCT = pa.struct([
    pa.field("name",       pa.string()),
    pa.field("type",       pa.string()),
    pa.field("is_ext_uri", pa.bool_()),
])

DATE_STRUCT = pa.struct([
    pa.field("value", pa.string()),
    pa.field("begin", pa.string()),
    pa.field("end",   pa.string()),
    pa.field("type",  pa.string()),
])

CONCEPT_STRUCT = pa.struct([
    pa.field("name",       pa.string()),
    pa.field("is_ext_uri", pa.bool_()),
])

PARQUET_SCHEMA = pa.schema([
    ("obj_id",         pa.string()),
    ("title",          pa.string()),
    ("lang_title",     pa.string()),
    ("lang_obj",       pa.string()),
    ("description",    pa.list_(pa.string())),
    ("provider_id",    pa.string()),
    ("dataset_id",     pa.string()),
    ("dc_type",        pa.list_(CONCEPT_STRUCT)),
    ("agents",         pa.list_(AGENT_STRUCT)),
    ("dates",          pa.list_(DATE_STRUCT)),
    ("dc_subject",     pa.list_(CONCEPT_STRUCT)),
    ("hierarchy_type", pa.int16()),
    ("mediatype",      pa.int16()),
    ("sector",         pa.int16()),
    ("is_part_of",     pa.bool_()),
])

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_DDB_VOCNET = "http://ddb.vocnet.org/"
_BARE_ID_RE = re.compile(r'^[A-Z0-9]{32}$')
_QUALIFIER_RE = re.compile(r'\([^)]*\)')


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_ext_uri(resource: str) -> bool:
    """True if resource is an HTTP URI that is not a bare 32-char DDB ID."""
    return bool(resource) and resource.startswith("http") and not _BARE_ID_RE.match(resource)


def _scalar_str(val) -> str | None:
    """Return the first non-empty string value from a cortex field."""
    if val is None:
        return None
    if isinstance(val, str):
        return val or None
    if isinstance(val, dict):
        return val.get("$") or None
    if isinstance(val, list):
        for item in val:
            result = _scalar_str(item)
            if result:
                return result
    return None


def _scalar_values(val) -> list[str]:
    """Extract all string values from a cortex field (scalar / dict / list)."""
    if val is None:
        return []
    if isinstance(val, str):
        return [val] if val else []
    if isinstance(val, dict):
        v = val.get("$") or ""
        return [v] if v else []
    if isinstance(val, list):
        out: list[str] = []
        for item in val:
            out.extend(_scalar_values(item))
        return out
    return []


def _parse_dc_date(raw: str) -> str | None:
    """Strip parenthesized qualifiers and brackets, return first normalized date value."""
    if not raw:
        return None
    clean = _QUALIFIER_RE.sub("", raw).strip().strip("[]").strip()
    if not clean:
        return None
    vals = normalize_date(clean)
    return vals[0] if vals else None


def _build_concept_labels(rdf: dict) -> dict[str, str]:
    """Build URI → prefLabel map from all Concept blocks in the record."""
    result: dict[str, str] = {}
    for c in coerce_list(rdf.get("Concept")):
        if not isinstance(c, dict):
            continue
        about = (c.get("about") or "").strip()
        if not about:
            continue
        for item in coerce_list(c.get("prefLabel")):
            if isinstance(item, dict):
                label = item.get("$") or ""
            elif isinstance(item, str):
                label = item
            else:
                continue
            if label:
                result[about] = label
                break
    return result


def _build_agent_name_map(rdf: dict) -> dict[str, str]:
    """Build URI → name map from Agent and Organization entities in the record."""
    result: dict[str, str] = {}
    for entity_type in ("Agent", "Organization"):
        for ent in coerce_list(rdf.get(entity_type)):
            if not isinstance(ent, dict):
                continue
            about = (ent.get("about") or "").strip()
            if not about:
                continue
            for key in ("prefLabel", "name", "altLabel"):
                for item in coerce_list(ent.get(key)):
                    if isinstance(item, dict):
                        label = item.get("$") or ""
                    elif isinstance(item, str):
                        label = item
                    else:
                        continue
                    if label:
                        result[about] = label
                        break
                if about in result:
                    break
    return result


def _agent_field(
    field_val,
    agent_type: str,
    agent_labels_pending: dict[str, str | None],
) -> list[dict]:
    """Convert creator/contributor/publisher field to {name, type, is_ext_uri} structs."""
    out: list[dict] = []
    for v in coerce_list(field_val):
        if isinstance(v, dict):
            name = v.get("$") or ""
            res  = v.get("resource") or ""
            ext  = _is_ext_uri(res)
            if ext:
                agent_labels_pending.setdefault(res, name or None)
            if name or res:
                out.append({"name": name, "type": agent_type, "is_ext_uri": ext})
        elif isinstance(v, str) and v:
            out.append({"name": v, "type": agent_type, "is_ext_uri": False})
    return out


def _lido_agents(
    cho: dict,
    rdf: dict,
    lido_labels: dict[str, str],
    agent_name_map: dict[str, str],
) -> list[dict]:
    """Extract LIDO participants from hasMet → Event.P11_had_participant."""
    out: list[dict] = []
    event_map = {
        e["about"]: e for e in coerce_list(rdf.get("Event"))
        if isinstance(e, dict) and e.get("about")
    }
    for hm in coerce_list(cho.get("hasMet")):
        if not isinstance(hm, dict):
            continue
        ev_ref = hm.get("resource")
        if not ev_ref:
            continue
        ev = event_map.get(ev_ref, {})
        ht = ev.get("hasType") or {}
        ht_uri = ht.get("resource") if isinstance(ht, dict) else None
        event_label = lido_labels.get(ht_uri or "", "unknown_event")
        for p in coerce_list(ev.get("P11_had_participant")):
            if not isinstance(p, dict):
                continue
            res  = p.get("resource") or ""
            name = p.get("$") or agent_name_map.get(res, "")
            ext  = _is_ext_uri(res)
            out.append({"name": name, "type": event_label, "is_ext_uri": ext})
    return out


def _timespan_to_date(ts: dict, date_type: str) -> dict | None:
    """Convert a TimeSpan dict to a {value, begin, end, type} struct."""
    ts_begin = (_scalar_values(ts.get("begin")) or [None])[0]
    ts_end   = (_scalar_values(ts.get("end"))   or [None])[0]
    if ts_begin is None and ts_end is None:
        pref = (_scalar_values(ts.get("prefLabel")) or [None])[0]
        return {"value": pref, "begin": None, "end": None, "type": date_type} if pref else None
    if ts_begin and ts_end and ts_begin == ts_end:
        return {"value": ts_begin, "begin": None, "end": None, "type": date_type}
    return {"value": None, "begin": ts_begin, "end": ts_end, "type": date_type}


def _lido_dates(
    events: list,
    ts_map: dict[str, dict],
    lido_uris: frozenset[str],
    date_type: str,
    counters: Counter[str] | None = None,
) -> list[dict]:
    """Extract date structs from LIDO events matching lido_uris via TimeSpan lookup.

    ts_map keys are trimmed TimeSpan abouts. Each occuredAt / occurredAt value (also a list) is looked up;
    a record-local link with no TimeSpan node gives no date and, if counters is given, counts
    link_dangling_origin (sprint-01 draft 50). Literals and http(s) links are not record-local and not counted.
    """
    out: list[dict] = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        ht = ev.get("hasType") or {}
        ht_uri = ht.get("resource") if isinstance(ht, dict) else None
        if ht_uri not in lido_uris:
            continue
        for oc in coerce_list(ev.get("occuredAt")) + coerce_list(ev.get("occurredAt")):
            ts_ref = oc.get("resource") if isinstance(oc, dict) else None
            if not isinstance(ts_ref, str) or not ts_ref.strip():
                continue
            ts_ref = ts_ref.strip()
            ts = ts_map.get(ts_ref)
            if ts is None:
                if counters is not None and not ts_ref.startswith(("http://", "https://")):
                    counters["link_dangling_origin"] += 1
                continue
            d = _timespan_to_date(ts, date_type)
            if d:
                out.append(d)
    return out


def _resolve_subject_items(
    field_val,
    concept_labels: dict[str, str],
    concept_labels_pending: dict[str, str | None],
) -> list[dict]:
    """Convert subject field values to {name, is_ext_uri} structs."""
    out: list[dict] = []
    for v in coerce_list(field_val):
        if isinstance(v, dict):
            lit = v.get("$") or ""
            res = v.get("resource") or ""
            is_ext = bool(res and _is_ext_uri(res) and not res.startswith(_DDB_VOCNET))
            if lit:
                out.append({"name": lit, "is_ext_uri": is_ext})
            elif is_ext:
                label = concept_labels.get(res)
                if label:
                    out.append({"name": label, "is_ext_uri": True})
                else:
                    concept_labels_pending.setdefault(res, None)
        elif isinstance(v, str) and v and not _BARE_ID_RE.match(v):
            out.append({"name": v, "is_ext_uri": False})
    return out


# ---------------------------------------------------------------------------
# Record extraction
# ---------------------------------------------------------------------------

def extract_record(
    data: dict,
    lido_labels: dict[str, str],
    counters: Counter[str] | None = None,
) -> tuple[dict, dict[str, str | None], dict[str, str | None]]:
    """Extract a Parquet row + pending label DB inserts from one record.

    counters, if given, gets link_dangling_origin (see _lido_dates).

    Returns:
        (parquet_row, concept_labels_pending, agent_labels_pending)
    """
    props     = data.get("properties") or {}
    prov_info = data.get("provider-info") or {}
    rdf       = (data.get("edm") or {}).get("RDF") or {}
    cho       = rdf.get("ProvidedCHO") or {}
    if isinstance(cho, list):
        cho = cho[0] if cho else {}

    events    = coerce_list(rdf.get("Event"))
    timespans = coerce_list(rdf.get("TimeSpan"))
    ts_map    = {
        t["about"].strip(): t for t in timespans
        if isinstance(t, dict) and isinstance(t.get("about"), str) and t["about"].strip()
    }

    concept_labels        = _build_concept_labels(rdf)
    agent_name_map        = _build_agent_name_map(rdf)
    concept_labels_pending: dict[str, str | None] = {}
    agent_labels_pending:   dict[str, str | None] = {}

    # -- title + lang_title --
    title_raw  = cho.get("title")
    title_str  = ""
    lang_title = ""
    if isinstance(title_raw, list):
        title_raw = title_raw[0] if title_raw else None
    if isinstance(title_raw, dict):
        title_str  = title_raw.get("$") or ""
        lang_title = title_raw.get("lang") or ""
    elif isinstance(title_raw, str):
        title_str = title_raw

    # -- lang_obj --
    lang_obj = _scalar_str(cho.get("language") or cho.get("dcTermsLanguage")) or ""

    # -- description --
    description = _scalar_values(cho.get("description"))

    # -- dc_type structs --
    dc_type: list[dict] = []
    for v in coerce_list(cho.get("dcType")):
        if isinstance(v, dict):
            lit = v.get("$") or ""
            res = v.get("resource") or ""
            is_ext = bool(res and not res.startswith(_DDB_VOCNET) and _is_ext_uri(res))
            if lit:
                dc_type.append({"name": lit, "is_ext_uri": is_ext})
            elif is_ext:
                label = concept_labels.get(res)
                if label:
                    dc_type.append({"name": label, "is_ext_uri": True})
                else:
                    concept_labels_pending.setdefault(res, None)
        elif isinstance(v, str) and v:
            dc_type.append({"name": v, "is_ext_uri": False})

    # -- dc_subject structs (three field variants) --
    dc_subj: list[dict] = []
    for key in ("dcSubject", "dcTermsSubject", "dcTermSubject"):
        dc_subj.extend(
            _resolve_subject_items(cho.get(key), concept_labels, concept_labels_pending)
        )

    # -- agents unified --
    agents: list[dict] = (
        _agent_field(cho.get("creator"),     "creation",    agent_labels_pending)
        + _agent_field(cho.get("dcPublisher") or cho.get("publisher"), "publication", agent_labels_pending)
        + _agent_field(cho.get("contributor"), "contribution", agent_labels_pending)
        + _lido_agents(cho, rdf, lido_labels, agent_name_map)
    )

    # -- dates unified --
    dates: list[dict] = []
    dc_date_raw = _scalar_str(cho.get("date"))
    if dc_date_raw:
        normed = _parse_dc_date(dc_date_raw)
        if normed:
            dates.append({"value": normed, "begin": None, "end": None, "type": "unknown_event"})
    for val in _scalar_values(cho.get("created")):
        dates.append({"value": val, "begin": None, "end": None, "type": "creation"})
    for val in _scalar_values(cho.get("issued")):
        dates.append({"value": val, "begin": None, "end": None, "type": "publication"})
    dates.extend(_lido_dates(events, ts_map, LIDO_CREATED, "creation", counters))
    dates.extend(_lido_dates(events, ts_map, LIDO_ISSUED,  "publication", counters))

    # -- mediatype / sector (int16) --
    mediatype: int | None = None
    sector:    int | None = None
    for c in coerce_list(rdf.get("Concept")):
        if not isinstance(c, dict):
            continue
        about = c.get("about") or ""
        if mediatype is None and "/medientyp/mt" in about:
            try:
                mediatype = int(about.rsplit("/mt", 1)[-1])
            except ValueError:
                pass
        if sector is None and "/sparte/sparte" in about:
            try:
                sector = int(about.rsplit("/sparte", 1)[-1])
            except ValueError:
                pass

    # -- hierarchy_type (int16) --
    raw_ht = (_scalar_values(cho.get("hierarchyType")) or [None])[0]
    htype: int | None = None
    if raw_ht:
        try:
            htype = int(raw_ht.replace("htype_", ""))
        except ValueError:
            pass

    row = {
        "obj_id":         props.get("item-id", ""),
        "title":          title_str,
        "lang_title":     lang_title,
        "lang_obj":       lang_obj,
        "description":    description,
        "provider_id":    prov_info.get("provider-ddb-id", ""),
        "dataset_id":     props.get("dataset-id", ""),
        "dc_type":        dc_type,
        "agents":         agents,
        "dates":          dates,
        "dc_subject":     dc_subj,
        "hierarchy_type": htype,
        "mediatype":      mediatype,
        "sector":         sector,
        "is_part_of":     bool(cho.get("isPartOf")),
    }
    return row, concept_labels_pending, agent_labels_pending


# ---------------------------------------------------------------------------
# prov.duckdb: shared nodes (prov_entities) and shared facts (prov_facts), draft 39 rule 8
# ---------------------------------------------------------------------------

FACTS_FLUSH = 500_000          # fact rows per append to prov_facts during the scan (module constant: tests set it)
REGEN_MEMORY_LIMIT = "2GB"     # DuckDB memory_limit for regenerate_prov_nq; the DISTINCT spills to disk beyond it

PROV_ENTITY_COLUMNS = (
    "uri", "entity_type", "label", "url", "identifier", "isil", "provider_uri",
    "dataset_uri", "xslt_uri", "raw_id", "revision", "version",
)
_DRAFT39_COLUMNS = {"dataset_uri", "xslt_uri", "raw_id", "revision", "version"}
_FACT_KINDS = ("src_type", "src_part", "src_conforms", "ds_type")

_PROV_ENTITIES_DDL = """
    CREATE TABLE IF NOT EXISTS prov_entities (
        uri          VARCHAR PRIMARY KEY,
        entity_type  VARCHAR NOT NULL,
        label        VARCHAR DEFAULT '',   -- foaf:name (provider), rdfs:label (dataset), label prefix (XSLT)
        url          VARCHAR DEFAULT '',   -- schema:url (provider), as delivered; checked on regen
        identifier   VARCHAR DEFAULT '',   -- dcterms:identifier (provider)
        isil         VARCHAR DEFAULT '',   -- provider ISIL (Decision 27)
        provider_uri VARCHAR DEFAULT '',   -- dataset → provider
        dataset_uri  VARCHAR DEFAULT '',   -- edm-set → dataset
        xslt_uri     VARCHAR DEFAULT '',   -- edm-set → XSLT
        raw_id       VARCHAR DEFAULT '',   -- dataset ID as delivered
        revision     VARCHAR DEFAULT '',   -- edm-set revision as delivered
        version      VARCHAR DEFAULT ''    -- XSLT mapping version as delivered
    )
"""
_PROV_FACTS_DDL = """
    CREATE TABLE IF NOT EXISTS prov_facts (
        subject_uri VARCHAR NOT NULL,
        kind        VARCHAR NOT NULL,      -- src_type | src_part | src_conforms | ds_type
        value       VARCHAR NOT NULL
    )
"""


class StaleProvDbError(RuntimeError):
    """A prov.duckdb from a prescan before draft 39, or one without its graph-level row."""


def _tables(conn: Any) -> set[str]:
    return {r[0] for r in conn.execute("SELECT table_name FROM information_schema.tables").fetchall()}


def _stale_signs(conn: Any, *, require_complete: bool) -> list[str]:
    """Signs that a prov.duckdb is from an older prescan (rule 8); with require_complete also an unfinished one."""
    tables = _tables(conn)
    signs: list[str] = []
    if "prov_entities" in tables:
        cols = {r[0] for r in conn.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'prov_entities'").fetchall()}
        if not _DRAFT39_COLUMNS <= cols:
            signs.append("prov_entities lacks the columns " + ", ".join(sorted(_DRAFT39_COLUMNS - cols)))
        n_old = conn.execute("SELECT count(*) FROM prov_entities WHERE entity_type = 'prov_xslt' "
                             "AND uri NOT LIKE 'urn:ddbedm:xslt:%:%'").fetchone()[0]
        if n_old:
            signs.append(f"{n_old} prov_xslt rows of the form urn:ddbedm:xslt:<version>")
        n_rows = conn.execute("SELECT count(*) FROM prov_entities").fetchone()[0]
        if "prov_facts" not in tables and n_rows:
            signs.append("no prov_facts table next to a non-empty prov_entities")
    if require_complete:
        if "prov_facts" not in tables:
            signs.append("no prov_facts table")
        if "prov_entities" not in tables or not conn.execute(
                "SELECT count(*) FROM prov_entities WHERE entity_type = 'prov_graph'").fetchone()[0]:
            signs.append("no prov_graph row")
    return signs


def check_prov_db(conn: Any, prov_db_path: Path, *, require_complete: bool) -> None:
    """Raise StaleProvDbError with the rule 8 message if the DB shows a sign of an older or unfinished prescan."""
    signs = _stale_signs(conn, require_complete=require_complete)
    if signs:
        raise StaleProvDbError(f"--prov-db {prov_db_path} is from an older prescan; delete it and rerun phase 0 "
                               f"({'; '.join(signs)})")


@contextmanager
def _locked_connect(prov_db_path: Path) -> Iterator[Any]:
    """Yield a read-write DuckDB connection to prov_db_path, held under its .lock flock and closed after."""
    import duckdb
    with open(str(prov_db_path) + ".lock", "a") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            conn = duckdb.connect(str(prov_db_path))
            try:
                yield conn
            finally:
                conn.close()
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)


_INSERT_SRC = "_insert_rows_src"   # a registered view shadows a table of the same name: no table is called this


def _insert_rows(
    conn: Any, table: str, columns: tuple[str, ...], rows: Sequence[Sequence[str | None]], *, or_ignore: bool = False,
) -> None:
    """One set-based insert of rows (str or None values) into table, through a registered Arrow table.

    Draft 39 amendment 1: the row-by-row inserts committed each row and blocked the shared prov.duckdb flock.
    INSERT OR IGNORE keeps an existing primary key, as before; a value that is not str or None raises
    pyarrow's ArrowTypeError.
    """
    if not rows:
        return
    batch = pa.table({col: pa.array([row[i] for row in rows], type=pa.string()) for i, col in enumerate(columns)})
    names = ", ".join(columns)
    conn.register(_INSERT_SRC, batch)
    try:
        conn.execute(f"INSERT {'OR IGNORE ' if or_ignore else ''}INTO {table} ({names}) "
                     f"SELECT {names} FROM {_INSERT_SRC}")
    finally:
        conn.unregister(_INSERT_SRC)


def init_prov_db(prov_db_path: Path) -> None:
    """Init step (rule 8): refuse a stale DB, then create prov_facts and prov_entities, under the flock."""
    with _locked_connect(prov_db_path) as conn:
        check_prov_db(conn, prov_db_path, require_complete=False)
        conn.execute(_PROV_FACTS_DDL)
        conn.execute(_PROV_ENTITIES_DDL)


def append_prov_facts(prov_db_path: Path, rows: list[ProvFact]) -> None:
    """Append shared-fact rows to prov_facts under the flock; the connection is closed before the lock goes."""
    if not rows:
        return
    with _locked_connect(prov_db_path) as conn:
        conn.execute(_PROV_FACTS_DDL)
        _insert_rows(conn, "prov_facts", ("subject_uri", "kind", "value"), list(rows))


def _write_prov_db(
    prov_db_path: Path,
    new_entities: dict[str, str],
    prov_meta: dict[str, dict[str, str]],
) -> None:
    """Lock-protected write of the shared-node keys and their stored columns to prov_entities (rule 8).

    A DB from an older prescan is refused (StaleProvDbError), never migrated.
    """
    with _locked_connect(prov_db_path) as conn:
        check_prov_db(conn, prov_db_path, require_complete=False)
        conn.execute(_PROV_FACTS_DDL)
        conn.execute(_PROV_ENTITIES_DDL)
        uris = list(new_entities)
        existing: set[str] = set()
        if uris:
            ph = ",".join("?" * len(uris))
            existing = {r[0] for r in conn.execute(
                f"SELECT uri FROM prov_entities WHERE uri IN ({ph})", uris).fetchall()}
        rows = []
        for uri, etype in new_entities.items():
            if uri in existing:
                continue
            meta = prov_meta.get(uri) or {}
            rows.append((uri, etype, *((meta.get(col) or "") for col in PROV_ENTITY_COLUMNS[2:])))
        _insert_rows(conn, "prov_entities", tuple(PROV_ENTITY_COLUMNS), rows, or_ignore=True)


def prov_meta_for(etype: str, v: ProvValues) -> dict[str, str]:
    """The stored columns of one shared node, from the values the emitter minted (rule 8)."""
    if etype == "prov_provider":
        return {"label": v.provider_name, "url": v.provider_uri, "identifier": v.provider_id,
                "isil": v.provider_isil}
    if etype == "prov_dataset":
        return {"label": v.dataset_label, "raw_id": v.dataset_id, "provider_uri": v.prov_uri}
    if etype == "prov_xslt":
        return {"label": v.label_prefix, "version": v.map_ver}
    if etype == "prov_edm_set":
        return {"dataset_uri": v.ds_uri, "xslt_uri": v.xslt_uri, "revision": v.revision}
    return {}


class ProvScan:
    """The graph/prov part of one prescan: shared-node keys in memory, shared facts flushed in batches."""

    def __init__(self, prov_db_path: Path, tokens: SchemaTokens) -> None:
        self.prov_db_path = prov_db_path
        self.tokens = tokens
        self.emitted: dict[str, str] = {}
        self.meta: dict[str, dict[str, str]] = {}
        self.facts: list[ProvFact] = []
        self._batch_seen: set[ProvFact] = set()
        self._ds_types: set[tuple[str, str]] = set()   # (dataset, type) over the whole scan: about 900 today
        self.fact_rows = 0

    def add(self, record: dict[str, Any], cho_uri: str) -> None:
        """Scan one record. Raises UnknownSourceTypeError for a source type not in the table (rule 4)."""
        new_keys: list[str] = []
        rec_facts: list[ProvFact] = []
        emit_prov_triples(record, cho_uri, GRAPH_PROV, self.emitted, tokens=self.tokens,
                          facts_out=rec_facts, new_keys=new_keys)
        if new_keys:
            values = prov_values(record, self.tokens)
            for key in new_keys:
                self.meta[key] = prov_meta_for(self.emitted[key], values)
        for fact in rec_facts:
            if fact[1] == "ds_type":
                pair = (fact[0], fact[2])
                if pair in self._ds_types:
                    continue
                self._ds_types.add(pair)
            elif fact in self._batch_seen:
                continue
            self._batch_seen.add(fact)
            self.facts.append(fact)
        if len(self.facts) >= FACTS_FLUSH:
            self.flush()

    def flush(self) -> None:
        """Append the buffered facts to prov_facts and start a new batch."""
        append_prov_facts(self.prov_db_path, self.facts)
        self.fact_rows += len(self.facts)
        self.facts.clear()
        self._batch_seen.clear()

    def close(self) -> None:
        """Final fact flush, then the shared-node rows."""
        self.flush()
        _write_prov_db(self.prov_db_path, dict(self.emitted), self.meta)


def regenerate_prov_nq(prov_db_path: Path, prov_out_path: Path, chunk_size: int = 100_000) -> int:
    """Write prov-shared.nq from prov.duckdb: shared nodes from prov_entities, shared facts from prov_facts.

    Every line is built from stored columns (rule 8). The facts come from a SELECT DISTINCT read in chunks of
    chunk_size rows, so memory does not grow with the number of source records. Overwrites prov_out_path and
    returns the number of lines written. Raises StaleProvDbError for an older or unfinished prov.duckdb.
    """
    import duckdb
    log = logging.getLogger(__name__)
    prov_out_path.parent.mkdir(parents=True, exist_ok=True)
    temp_dir = prov_out_path.parent / (prov_out_path.name + ".duckdb-tmp")
    conn = duckdb.connect(str(prov_db_path), read_only=True)
    n_lines = isil_unparsed = url_skipped = 0
    try:
        check_prov_db(conn, prov_db_path, require_complete=True)
        conn.execute(f"SET memory_limit = '{REGEN_MEMORY_LIMIT}'")
        conn.execute("SET temp_directory = '{}'".format(str(temp_dir).replace("'", "''")))
        conn.execute("SET preserve_insertion_order = false")
        entities = conn.execute(
            f"SELECT {', '.join(PROV_ENTITY_COLUMNS)} FROM prov_entities ORDER BY entity_type, uri").fetchall()
        with open(prov_out_path, "w", encoding="utf-8") as out:
            for row in entities:
                lines, isil_bad, url_bad = _entity_lines(dict(zip(PROV_ENTITY_COLUMNS, row)))
                isil_unparsed += isil_bad
                url_skipped += url_bad
                out.writelines(line + "\n" for line in lines)
                n_lines += len(lines)
            kinds = ", ".join(f"'{k}'" for k in _FACT_KINDS)
            cur = conn.execute(
                "SELECT DISTINCT subject_uri, kind, value FROM prov_facts "
                f"WHERE kind IN ({kinds}) AND (kind = 'src_type' OR value <> '')")
            while True:
                chunk = cur.fetchmany(chunk_size)
                if not chunk:
                    break
                out.writelines(prov_fact_line(s, k, v, GRAPH_PROV) + "\n" for s, k, v in chunk)
                n_lines += len(chunk)
        multi = dict(conn.execute(
            "SELECT kind, count(*) FROM (SELECT subject_uri, kind FROM "
            "(SELECT DISTINCT subject_uri, kind, value FROM prov_facts "
            " WHERE kind IN ('src_part', 'ds_type') AND value <> '') "
            "GROUP BY subject_uri, kind HAVING count(*) > 1) GROUP BY kind").fetchall())
    finally:
        conn.close()
    if isil_unparsed:
        log.warning("prov-shared: %d provider ISIL values are not ZDB organisation IRIs; no ISIL line written",
                    isil_unparsed)
    if url_skipped:
        log.warning("prov-shared: prov_iri_skipped_provider_uri %d (provider-uri not an absolute IRI; "
                    "no schema:url line)", url_skipped)
    log.info("prov-shared: prov_source_multi_dataset %d, prov_dataset_multi_type %d",
             multi.get("src_part", 0), multi.get("ds_type", 0))
    return n_lines


def _entity_lines(e: dict[str, str]) -> tuple[list[str], int, int]:
    """Lines of one prov_entities row, plus (ISIL unparsed, provider-uri skipped) counts."""
    from .utils import isil_triples, make_nq

    def _nq(s: str, p: str, o: str) -> str:
        return make_nq(f"<{s}>", f"<{p}>", o, GRAPH_PROV)

    uri, etype = e["uri"], e["entity_type"]
    isil_bad = url_bad = 0
    lines: list[str] = []
    if etype == "prov_graph":
        lines = prov_graph_level_lines(GRAPH_PROV)
    elif etype == "prov_xslt":
        lines = xslt_lines(uri, e["label"], e["version"], GRAPH_PROV)
    elif etype == "prov_edm_set":
        lines = edm_set_lines(uri, e["xslt_uri"], e["revision"], e["dataset_uri"], GRAPH_PROV)
    elif etype == "prov_ddb":
        lines = [
            _nq(uri, RDF_TYPE,  f"<{PROV_AGENT}>"),
            _nq(uri, RDF_TYPE,  f"<{FOAF_ORG}>"),
            _nq(uri, FOAF_NAME, '"Deutsche Digitale Bibliothek"'),
        ]
    elif etype == "prov_provider":
        lines = [_nq(uri, RDF_TYPE, f"<{PROV_AGENT}>"), _nq(uri, RDF_TYPE, f"<{FOAF_ORG}>")]
        if e["label"]:
            lines.append(_nq(uri, FOAF_NAME, f'"{_escape_literal(e["label"])}"'))
        if e["url"]:
            if is_safe_absolute_iri(e["url"]):
                lines.append(_nq(uri, SCHEMA_URL, f"<{e['url']}>"))
            else:
                url_bad = 1
        if e["identifier"]:
            lines.append(_nq(uri, DCTERMS_ID, f'"{_escape_literal(e["identifier"])}"'))
        if e["isil"]:
            # Decision 27: same helper as emit_prov_triples, so both writers agree
            pairs = isil_triples(e["isil"])
            lines += [_nq(uri, pred, obj_nt) for pred, obj_nt in pairs]
            isil_bad = 0 if pairs else 1
    elif etype == "prov_dataset":
        lines = [
            _nq(uri, RDF_TYPE,   f"<{DCAT_DATASET}>"),
            _nq(uri, RDF_TYPE,   f"<{PROV_ENTITY}>"),
            _nq(uri, DCTERMS_ID, f'"{_escape_literal(e["raw_id"])}"'),
        ]
        if e["label"]:
            lines.append(_nq(uri, RDFS_LABEL, f'"{_escape_literal(e["label"])}"@de'))
        if e["provider_uri"]:
            lines.append(_nq(uri, PROV_ATTRIBUTED, f"<{e['provider_uri']}>"))
    return lines, isil_bad, url_bad


# ---------------------------------------------------------------------------
# Label DB writes
# ---------------------------------------------------------------------------

def _write_labels_db(
    db_path: Path,
    table: str,
    pending: dict[str, str | None],
) -> None:
    """Lock-protected INSERT OR IGNORE of (uri, label) pairs into a labels DuckDB."""
    if not pending:
        return
    with _locked_connect(db_path) as conn:   # closed on an error too (draft 39 amendment 1)
        conn.execute(f"""
            CREATE TABLE IF NOT EXISTS {table} (
                uri   VARCHAR PRIMARY KEY,
                label VARCHAR
            )
        """)
        _insert_rows(conn, table, ("uri", "label"), list(pending.items()), or_ignore=True)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Pass 1 prescan: PROV-O shared nodes + label DBs + Parquet"
    )
    sub = parser.add_subparsers(dest="cmd")

    # subcommand: regen — generate prov-shared.nq from prov.duckdb metadata columns
    regen = sub.add_parser("regen", help="Generate prov-shared.nq from prov.duckdb metadata")
    regen.add_argument("--prov-db",  type=Path, required=True, dest="prov_db")
    regen.add_argument("--prov-out", type=Path, required=True, dest="prov_out")

    parser.add_argument("--db",                type=Path,
                        help="Sector SQLite file (objs table, bufgz column)")
    parser.add_argument("--prov-db",           type=Path, dest="prov_db",
                        help="Shared prov.duckdb (prov_entities table); created if absent")
    parser.add_argument("--concept-labels-db", type=Path, dest="concept_labels_db",
                        help="Shared concept_labels.duckdb; created if absent")
    parser.add_argument("--agent-labels-db",   type=Path, dest="agent_labels_db",
                        help="Shared agent_labels.duckdb; created if absent")
    parser.add_argument("--lido",              type=Path,
                        help="lido_event_types.csv (resource → label)")
    parser.add_argument("--parquet-out",       type=Path, dest="parquet_out",
                        help="Per-sector Parquet output")
    parser.add_argument("--schema-tokens",     type=Path, dest="schema_tokens", default=DEFAULT_SCHEMA_TOKENS,
                        help="Source schema → token table (draft 39; default data/reference/"
                             "ddb-source-schema-tokens.csv)")
    args = parser.parse_args()

    if args.cmd == "regen":
        logging.basicConfig(level=logging.INFO,
                            format="%(asctime)s %(levelname)-8s %(message)s",
                            datefmt="%Y-%m-%d %H:%M:%S")
        log = logging.getLogger(__name__)
        try:
            n = regenerate_prov_nq(args.prov_db, args.prov_out)
        except StaleProvDbError as exc:
            sys.exit(f"ERROR: {exc}")
        log.info("Regenerated %s: %d lines", args.prov_out, n)
        return

    # Validate required args for the default scan mode
    missing = [f for f, v in [
        ("--db", args.db), ("--prov-db", args.prov_db),
        ("--concept-labels-db", args.concept_labels_db),
        ("--agent-labels-db", args.agent_labels_db),
        ("--lido", args.lido), ("--parquet-out", args.parquet_out),
    ] if v is None]
    if missing:
        parser.error(f"required arguments missing: {', '.join(missing)}")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    log = logging.getLogger(__name__)

    # Ensure all output parent directories exist and parquet path is writable
    for p in (args.prov_db, args.concept_labels_db, args.agent_labels_db, args.parquet_out):
        p.parent.mkdir(parents=True, exist_ok=True)
    args.parquet_out.touch()

    try:
        tokens = load_schema_tokens(args.schema_tokens)
    except ValueError as exc:
        sys.exit(f"ERROR: {exc}")
    # init step (rule 8): refuse an older prov.duckdb before any work, create the tables under the flock
    try:
        init_prov_db(args.prov_db)
    except StaleProvDbError as exc:
        sys.exit(f"ERROR: {exc}")
    prov_scan = ProvScan(args.prov_db, tokens)

    # Load LIDO event type labels
    lido_labels: dict[str, str] = {}
    with open(args.lido, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            lido_labels[row["resource"]] = row["label"]
    log.info("Loaded %d LIDO labels from %s", len(lido_labels), args.lido.name)

    PARQUET_FLUSH = 500_000  # rows per flush

    # Scan accumulators
    concept_labels_all: dict[str, str | None] = {}
    agent_labels_all:   dict[str, str | None] = {}
    parquet_buf: list[dict]                  = []
    parquet_writer: pq.ParquetWriter | None  = None
    parquet_total = 0

    def _flush_parquet() -> None:
        nonlocal parquet_writer, parquet_total
        if not parquet_buf:
            return
        arrays = {col: [r.get(col) for r in parquet_buf] for col in PARQUET_SCHEMA.names}
        table  = pa.table(arrays, schema=PARQUET_SCHEMA)
        if parquet_writer is None:
            parquet_writer = pq.ParquetWriter(str(args.parquet_out), PARQUET_SCHEMA)
        parquet_writer.write_table(table)
        parquet_total += len(parquet_buf)
        parquet_buf.clear()

    db_conn = sqlite3.connect(str(args.db))
    cur = db_conn.cursor()
    cur.execute("SELECT COUNT(*) FROM objs")
    total = cur.fetchone()[0]
    log.info("Scanning %s (%d records)", args.db.name, total)

    cur.execute("SELECT uid, bufgz FROM objs WHERE bufgz IS NOT NULL ORDER BY rowid")
    processed = errors = 0
    timespan_ctr: Counter[str] = Counter()

    for uid, blob in cur:
        try:
            data = json.loads(gzip.decompress(blob))
        except Exception as exc:
            log.warning("uid=%s decompress/parse error: %s", uid, exc)
            errors += 1
            continue

        props  = data.get("properties") or {}
        obj_id = props.get("item-id") or uid
        cho_uri = DDB_ITEM_BASE + obj_id
        cho_subj_nt = f"<{cho_uri}> "

        # PROV-O: shared-node keys + stored columns, shared facts in batches (draft 39 rule 8)
        try:
            prov_scan.add(data, cho_uri)
        except UnknownSourceTypeError as exc:
            sys.exit(f"ERROR: uid={uid}: {exc}")

        # Parquet row + pending label dicts
        try:
            row, cpending, apending = extract_record(data, lido_labels, timespan_ctr)
            parquet_buf.append(row)
            for k, v in cpending.items():
                concept_labels_all.setdefault(k, v)
            for k, v in apending.items():
                agent_labels_all.setdefault(k, v)
        except Exception as exc:
            log.warning("uid=%s extract error: %s", uid, exc)
            errors += 1

        processed += 1
        if processed % 100_000 == 0:
            log.info("  %d / %d", processed, total)
        if len(parquet_buf) >= PARQUET_FLUSH:
            _flush_parquet()
            log.info("  Parquet flush: %d rows written so far", parquet_total)

    db_conn.close()
    _flush_parquet()
    if parquet_writer:
        parquet_writer.close()
    log.info("Time-span links of origin events without a TimeSpan node (draft 50): %d",
             timespan_ctr["link_dangling_origin"])
    log.info("Scan complete: %d processed, %d errors, %d Parquet rows",
             processed, errors, parquet_total)

    # After scan: last fact batch, then the shared-node rows
    log.info("Writing prov.duckdb (%d shared nodes, %d fact rows)",
             len(prov_scan.emitted), prov_scan.fact_rows + len(prov_scan.facts))
    prov_scan.close()

    log.info("Writing concept_labels.duckdb (%d URIs)", len(concept_labels_all))
    _write_labels_db(args.concept_labels_db, "concept_labels", concept_labels_all)

    log.info("Writing agent_labels.duckdb (%d URIs)", len(agent_labels_all))
    _write_labels_db(args.agent_labels_db, "agent_labels", agent_labels_all)

    log.info("Done.")


if __name__ == "__main__":
    main()
