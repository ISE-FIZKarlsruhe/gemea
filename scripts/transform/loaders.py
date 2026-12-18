"""Config loaders: CSV and JSON dispatch/alignment tables."""

from __future__ import annotations

import csv
import json
import re
import unicodedata
from functools import cache
from pathlib import Path

from .agent_resolution import GND_HYPHEN_RE, URI_FORMS, AgentLinks, target_key
from .constants import DEFAULT_SCHEMA_TOKENS, LIDO_UNKNOWN_EVENT_TYPES
from .utils import SchemaTokens, _expand_prefix, split_uri_value


def load_ids(path: Path) -> set[str]:
    """Load ids-all-goethe-faust.txt. Returns set of 32-char object IDs."""
    with open(path, encoding="utf-8") as fh:
        return {line.strip() for line in fh if line.strip()}


_ID_RE = re.compile(r"[A-Z0-9]{32}")
PT_CHO_COLUMNS = ("physicalthing_id", "cho_id", "status")


def load_pt_cho_links(path: Path) -> dict[str, str]:
    """Load the PhysicalThing → CHO link table (draft 18): physicalthing_id → cho_id for status 'linked'.

    Raises ValueError for a missing column, an ID that is not 32 characters [A-Z0-9], or a PhysicalThing
    linked twice; other status values (ambiguous) are skipped.
    """
    links: dict[str, str] = {}
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in PT_CHO_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"missing column(s) {', '.join(missing)} (need {', '.join(PT_CHO_COLUMNS)})")
        for line_no, row in enumerate(reader, 2):
            if row["status"].strip() != "linked":
                continue
            pt_id, cho_id = row["physicalthing_id"].strip(), row["cho_id"].strip()
            for value in (pt_id, cho_id):
                if not _ID_RE.fullmatch(value):
                    raise ValueError(f"line {line_no}: {value!r} is not a 32-character DDB ID")
            if pt_id in links:
                raise ValueError(f"line {line_no}: PhysicalThing {pt_id} is linked twice")
            links[pt_id] = cho_id
    return links


def load_htype_map(path: Path) -> dict[str, tuple[list[str], list[str]]]:
    """Load lookup_htype_doco_rico.csv.

    Returns dict[htype_code] → ([rdf_type_iri, ...], [rst_iri, ...]).
    rdf_type may be comma-separated (e.g. 'rico:Record, rico:RecordPart').
    Rows where all rdf_types are 'pending' or empty are excluded.
    """
    result: dict = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            type_iris: list[str] = []
            for part in (row.get("rdf_type", "") or "").split(","):
                part = part.strip()
                if part and part != "pending":
                    type_iris.append(_expand_prefix(part))
            if not type_iris:
                continue
            rst_iris: list[str] = []
            for part in (row.get("has_record_set_type", "") or "").split(","):
                part = part.strip()
                if part:
                    rst_iris.append(_expand_prefix(part))
            result[row["htype_code"].strip()] = (type_iris, rst_iris)
    return result


def load_mediatype_class(path: Path) -> dict[tuple[str, str], dict]:
    """Load lookup_mediatype_class.csv.

    Returns dict[(sparte_iri, mediatype_iri)] → row dict with keys:
      use_htype (bool), rdf_type_w (str), rdf_type_m (str).
    CURIEs in rdf_type_w/rdf_type_m are expanded to full IRIs.
    """
    result: dict = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            key = (row["sparte"].strip(), row["mediatype"].strip())
            result[key] = {
                "use_htype":  row["use_htype"].strip().lower() == "true",
                "rdf_type_w": _expand_prefix(row["rdf_type_w"].strip()),
                "rdf_type_m": _expand_prefix(row["rdf_type_m"].strip()),
            }
    return result


def load_class_prop_alignment(path: Path) -> dict[tuple[str, str], str]:
    """Load lookup_class_prop_alignment.csv.

    Returns dict[(target_class_curie, edm_prop_curie)] → target_prop_iri.
    Rows where target_prop is empty or 'N/A' are skipped.
    """
    result: dict = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            target_prop = row.get("target_prop", "").strip()
            if not target_prop or target_prop in ("N/A", "TBD", "skip"):
                continue
            key = (
                _expand_prefix(row["target_class"].strip()),
                _expand_prefix(row["edm_prop"].strip()),
            )
            result[key] = _expand_prefix(target_prop)
    return result


def load_lido_event_types(path: Path) -> dict[str, dict[str, str]]:
    """Load lido_event_types.csv.

    Returns dict[lido_uri] → {col_name: expanded_iri}.
    Columns: rdam_agent_prop, rdaw_agent_prop, rico_agent_prop, dc_agent_fallback (agents);
    rdaw_place_prop, dc_place_fallback (event place of a Work-level record). The VRA columns are
    gone (cls-D02); rdam_place_prop is in the file but not read (sprint-01 draft 27).
    """
    cols = [
        "rdam_agent_prop", "rdaw_agent_prop",
        "rico_agent_prop", "dc_agent_fallback",
        "rdaw_place_prop", "dc_place_fallback",
    ]
    result: dict = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            uri = row.get("resource", "").strip()
            if not uri:
                continue
            result[uri] = {
                col: _expand_prefix(row.get(col, "").strip())
                for col in cols
            }
    return result


SPEECH_TERMS_KEY = "speech_subject_terms"   # top-level list in audio_type2class.json (draft 33)


def load_ereignis_event_types(path: Path) -> dict[str, str]:
    """Load lookup_ereignis_event_type.csv (draft 45): exact "Ereignis" label → LIDO event-type URI.

    Raises ValueError on a missing column, an empty or duplicate label, or a resource in
    LIDO_UNKNOWN_EVENT_TYPES; OSError on a missing file.
    """
    result: dict[str, str] = {}
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        missing = {"label", "resource"} - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: missing column(s) {', '.join(sorted(missing))}")
        for line_no, row in enumerate(reader, start=2):
            label, resource = row["label"] or "", (row["resource"] or "").strip()
            if not label.strip() or not resource:
                raise ValueError(f"{path}:{line_no}: empty label or resource")
            if label in result:
                raise ValueError(f"{path}:{line_no}: duplicate label {label!r}")
            if resource in LIDO_UNKNOWN_EVENT_TYPES:
                raise ValueError(f"{path}:{line_no}: {resource} is the unknown event type")
            result[label] = resource
    return result


def load_audio_type2class(path: Path) -> dict[tuple[str, str], str]:
    """Load audio_type2class.json.

    Returns dict[(sector_iri_or_empty, dc_type_de)] → group char ('A', 'B', or 'C').
    Sector-agnostic entries (no sector field) use "" as the sector key.
    Sector-specific entries use the full IRI (http://ddb.vocnet.org/sparte/sparteXXX).
    """
    from .constants import _SECTOR_PREFIX
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    _SKIP = {"_doc", "Muster", SPEECH_TERMS_KEY}
    result: dict = {}
    for dc_type, entry in raw.items():
        if dc_type in _SKIP or not isinstance(entry, dict):
            continue
        group = entry.get("group", "").strip()
        if not group:
            continue
        sector_code = entry.get("sector") or ""
        sector_iri  = (_SECTOR_PREFIX + sector_code) if sector_code else ""
        result[(sector_iri, dc_type)] = group
    return result


def load_speech_subject_terms(path: Path) -> tuple[str, ...]:
    """Load the speech_subject_terms list of audio_type2class.json (draft 33, cls-D37).

    Returns the terms NFC-normalised, in file order; () if the key is missing.
    Raises ValueError for a value that is not a list of strings, an empty or whitespace-only term
    (it would match at every boundary), or a duplicate term after NFC and case folding.
    """
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    if SPEECH_TERMS_KEY not in raw:
        return ()
    value = raw[SPEECH_TERMS_KEY]
    if not isinstance(value, list) or not all(isinstance(t, str) for t in value):
        raise ValueError(f"{path}: {SPEECH_TERMS_KEY} must be a list of strings")
    terms: list[str] = []
    seen: set[str] = set()
    for term in value:
        norm = unicodedata.normalize("NFC", term).strip()
        if not norm:
            raise ValueError(f"{path}: {SPEECH_TERMS_KEY} has an empty or whitespace-only term")
        key = norm.casefold()
        if key in seen:
            raise ValueError(f"{path}: {SPEECH_TERMS_KEY} has the duplicate term {term!r}")
        seen.add(key)
        terms.append(norm)
    return tuple(terms)


SCHEMA_TOKEN_COLUMNS = ["type", "token", "label"]
_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9-]*")


def load_schema_tokens(path: Path) -> SchemaTokens:
    """Load ddb-source-schema-tokens.csv (draft 39 rule 4): source type → (token, label prefix).

    Raises ValueError for a missing file, other columns, an empty or malformed token, an empty label,
    a duplicate type or token, a type with a blank, or no row for the empty type (the unknown schema).
    """
    if not path.is_file():
        raise ValueError(f"schema token table {path} not found")
    rows: dict[str, tuple[str, str]] = {}
    tokens: set[str] = set()
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != SCHEMA_TOKEN_COLUMNS:
            raise ValueError(f"{path}: columns must be {','.join(SCHEMA_TOKEN_COLUMNS)}, got {reader.fieldnames}")
        for line_no, row in enumerate(reader, 2):
            source_type, token, label = (row[c] or "" for c in SCHEMA_TOKEN_COLUMNS)
            if source_type != source_type.strip() or token != token.strip():
                raise ValueError(f"{path} line {line_no}: type and token must not have leading or trailing blanks")
            if not _TOKEN_RE.fullmatch(token):
                raise ValueError(f"{path} line {line_no}: token {token!r} must be lower-case letters, digits, '-'")
            if not label.strip():
                raise ValueError(f"{path} line {line_no}: empty label")
            if any(c.isspace() for c in source_type):
                raise ValueError(f"{path} line {line_no}: type {source_type!r} holds a blank")
            if source_type in rows:
                raise ValueError(f"{path} line {line_no}: duplicate type {source_type!r}")
            if token in tokens:
                raise ValueError(f"{path} line {line_no}: duplicate token {token!r}")
            rows[source_type] = (token, label)
            tokens.add(token)
    if "" not in rows:
        raise ValueError(f"{path}: no row for the empty type (the unknown schema)")
    return SchemaTokens(path=path, rows=rows)


@cache
def default_schema_tokens() -> SchemaTokens:
    """The table at DEFAULT_SCHEMA_TOKENS, loaded once (callers of transform_record that pass none)."""
    return load_schema_tokens(DEFAULT_SCHEMA_TOKENS)


AGENT_LINK_TABLES = ("link_table", "link_tiers", "build_info")


def load_agent_links(path: Path, forms: tuple[str, ...]) -> AgentLinks:
    """Read the agent link table (build_agent_link_table.py) read-only: T1 labels, T4 labels, build_info.

    Raises ValueError for a missing file, a file DuckDB cannot open (another storage version, not a DuckDB
    file), a missing table, or a uri_form that is not one of URI_FORMS.
    """
    unknown = [form for form in forms if form not in URI_FORMS]
    if unknown:
        raise ValueError(f"unknown uri_form {unknown}; allowed: {', '.join(URI_FORMS)}")
    if not path.is_file():
        raise ValueError("file not found")
    import duckdb
    try:
        conn = duckdb.connect(str(path), read_only=True)
    except duckdb.Error as exc:
        raise ValueError(f"DuckDB {duckdb.__version__} cannot open it: {exc}") from exc
    try:
        tables = {row[0] for row in conn.sql("SELECT table_name FROM information_schema.tables").fetchall()}
        missing = [t for t in AGENT_LINK_TABLES if t not in tables]
        if missing:
            raise ValueError(f"table(s) {', '.join(missing)} missing (not an agent link table?)")
        labels = {label: (uri, form) for label, uri, form in
                  conn.sql("SELECT label, uri, uri_form FROM link_table").fetchall()}
        t4 = {row[0] for row in conn.sql("SELECT label FROM link_tiers WHERE tier = 'T4'").fetchall()}
        info = dict(conn.sql("SELECT key, value FROM build_info").fetchall())
    finally:
        conn.close()
    return AgentLinks(labels=labels, t4=t4, forms=frozenset(forms), build_info=info)


def load_agent_uris(path: Path) -> tuple[frozenset[str], int]:
    """Draft 34 amendment 3: the check-digit GND target keys of the corpus agent set, and its row count.

    Reads table agent_labels(uri, label) as the prescan writes it, read-only; every uri is split with
    split_uri_value and only target keys matching GND_HYPHEN_RE are kept. Raises ValueError for a missing
    file, a file DuckDB cannot open, a missing agent_labels table or one with 0 rows.
    """
    if not path.is_file():
        raise ValueError("file not found")
    import duckdb
    try:
        conn = duckdb.connect(str(path), read_only=True)
    except duckdb.Error as exc:
        raise ValueError(f"DuckDB {duckdb.__version__} cannot open it: {exc}") from exc
    try:
        tables = {row[0] for row in conn.sql("SELECT table_name FROM information_schema.tables").fetchall()}
        if "agent_labels" not in tables:
            raise ValueError("table agent_labels missing (not a prescan agent_labels.duckdb?)")
        rows = conn.sql("SELECT uri FROM agent_labels").fetchall()
    finally:
        conn.close()
    if not rows:
        raise ValueError("table agent_labels has 0 rows")
    keys = {target_key(part) for (uri,) in rows for part in split_uri_value(str(uri or "").strip())}
    return frozenset(k for k in keys if GND_HYPHEN_RE.match(k)), len(rows)
