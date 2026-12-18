"""Utility functions: N-Quads formatting, URI minting, value normalisation."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import langcodes

from .constants import (
    AgentDict, NQuad, NQList,
    EVENT_TYPE_VIEW_KEYS,
    GEMEA_BASE, DDB_ITEM_BASE,
    _PREFIXES, _MEDIATYPE_PREFIX, _SECTOR_PREFIX,
    OWL_SAMEAS, WDT_ISIL, ZDB_ORG_BASE, MEDIATYPE_PRECEDENCE, GND_HTTP, GND_HTTPS,
)

# Characters forbidden inside N-Triples IRI references (RFC 3987 + NT spec)
_IRI_UNSAFE_RE = re.compile(r'[\x00-\x20<>"{}|\\^`\x7f]')
_BR_RE         = re.compile(r'<br\s*/?\s*>', re.IGNORECASE)
# Finite xsd:float / xsd:decimal lexical form (no INF, NaN, underscores or hex)
_NUMERIC_RE    = re.compile(r'[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?')


def _sanitize_iri(iri: str) -> str:
    """Percent-encode characters illegal inside NT IRI references."""
    return _IRI_UNSAFE_RE.sub(lambda m: f"%{ord(m.group()):02X}", iri)


_ABSOLUTE_IRI_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


def is_safe_absolute_iri(value: str) -> bool:
    """True for an absolute IRI (scheme first) with no character illegal in an NT IRI (draft 39 rule 6)."""
    return bool(_ABSOLUTE_IRI_RE.match(value)) and not _IRI_UNSAFE_RE.search(value)


class UnknownSourceTypeError(ValueError):
    """A source.description.record.type that is not in the schema token table (draft 39 rule 4)."""


@dataclass(frozen=True)
class SchemaTokens:
    """Source schema → (token, label prefix) table, ddb-source-schema-tokens.csv (draft 39 rule 4)."""

    path: Path
    rows: dict[str, tuple[str, str]]

    def lookup(self, source_type: str) -> tuple[str, str]:
        """(token, label prefix) for a stripped source type; '' is the unknown schema."""
        try:
            return self.rows[source_type]
        except KeyError:
            raise UnknownSourceTypeError(
                f"source type {source_type!r} is not in the schema token table {self.path}; add a row for it"
            ) from None


def isil_triples(value: str) -> list[tuple[str, str]]:
    """(predicate IRI, object N-Triples term) pairs for a provider ISIL value (Decision 27).

    A ZDB organisation IRI (http or https) with one path segment gives wdt:P791 "<code>" and
    owl:sameAs <IRI>; anything else gives [] and the caller counts it.
    """
    iri = value.strip()
    rest = ""
    for base in (ZDB_ORG_BASE, ZDB_ORG_BASE.replace("http://", "https://", 1)):
        if iri.startswith(base):
            rest = iri[len(base):]
            break
    if not rest or "/" in rest:
        return []
    return [(WDT_ISIL, f'"{_escape_literal(rest)}"'), (OWL_SAMEAS, f"<{_sanitize_iri(iri)}>")]


def canonical_gnd(iri: str) -> str:
    """The https form of a GND entity IRI (tgdk-D26); any other IRI unchanged.

    Only the exact prefix http://d-nb.info/gnd/ counts, so the GND ontology namespace
    (https://d-nb.info/standards/…) and other hosts are never touched.
    """
    return GND_HTTPS + iri[len(GND_HTTP):] if iri.startswith(GND_HTTP) else iri


def canonical_gnd_line(line: str) -> tuple[str, int]:
    """Rewrite an http GND subject and IRI object of one N-Quads line to https; return (line, terms rewritten).

    A literal object starts with a quote, so it never matches; predicates and graph IRIs are never GND IRIs.
    """
    subject, sep, rest = line.partition(" ")
    predicate, sep2, obj_and_graph = rest.partition(" ")
    if not sep2:
        return line, 0
    count = 0
    if subject.startswith("<" + GND_HTTP):
        subject = "<" + GND_HTTPS + subject[len(GND_HTTP) + 1:]
        count += 1
    if obj_and_graph.startswith("<" + GND_HTTP):
        obj_and_graph = "<" + GND_HTTPS + obj_and_graph[len(GND_HTTP) + 1:]
        count += 1
    if not count:
        return line, 0
    return f"{subject}{sep}{predicate}{sep2}{obj_and_graph}", count


def make_nq(s_nt: str, p_nt: str, o_nt: str, graph_iri: str) -> NQuad:
    """Return one N-Quads line."""
    return f"{s_nt} {p_nt} {o_nt} <{graph_iri}> ."


def coerce_list(val: object) -> list:
    """Normalise None/dict/list to a list."""
    if val is None:
        return []
    if isinstance(val, dict):
        return [val]
    if isinstance(val, list):
        return val
    return []


def _expand_prefix(curie: str) -> str:
    """Expand a CURIE (e.g. 'rdam:P30134') to a full IRI."""
    for prefix, base in _PREFIXES.items():
        if curie.startswith(prefix + ":"):
            return base + curie[len(prefix) + 1:]
    return curie


def _to_curie(iri: str) -> str:
    """Collapse a full IRI to a CURIE using _PREFIXES; return IRI unchanged if no match."""
    for prefix, base in _PREFIXES.items():
        if iri.startswith(base):
            return f"{prefix}:{iri[len(base):]}"
    return iri


def mint_cho_uri(obj_id: str) -> str:
    """Return the minted GeMeA mocho CHO URI for a 32-char DDB object ID (D22)."""
    return GEMEA_BASE + obj_id


def mint_bare_id(entity_class: str, raw_id: str, obj_id: str | None = None) -> str:
    """Expand a bare ID to a full URI (D27).

    ProvidedCHO bare IDs → DDB item URI.
    Event bare IDs with obj_id → urn:ddbedm:<obj_id>:<id>: DDB reuses one event ID in records whose
    events differ, so the ID is scoped by its record (D27 amendment, cls-D53 amendment, draft 08).
    All other entity types, and Event without obj_id → urn:ddbedm:<id>.
    Full URIs and URNs are returned unchanged.
    """
    if raw_id.startswith(("http", "urn")):
        return raw_id
    if entity_class == "ProvidedCHO":
        return DDB_ITEM_BASE + raw_id
    if entity_class == "Event" and obj_id:
        return f"urn:ddbedm:{obj_id}:{raw_id}"
    return f"urn:ddbedm:{raw_id}"


def _escape_literal(s: str) -> str:
    """Escape characters illegal in N-Triples/N-Quads literal content."""
    s = _BR_RE.sub('\n', s)
    return (s.replace("\\", "\\\\")
             .replace('"', '\\"')
             .replace("\n", "\\n")
             .replace("\r", "\\r")
             .replace("\t", "\\t"))


def _build_iana_collection_codes() -> frozenset[str]:
    """Return all IANA language subtags with Scope: collection, read from the
    registry bundled with langcodes. Falls back to empty set on any error."""
    try:
        registry = (Path(langcodes.__file__).parent / "data" / "language-subtag-registry.txt").read_text()
    except Exception:
        return frozenset()
    codes: set[str] = set()
    in_language_block = is_collection = False
    subtag = ""
    for line in registry.splitlines():
        if line == "%%":
            if in_language_block and is_collection and subtag:
                codes.add(subtag)
            in_language_block = is_collection = False
            subtag = ""
        elif line == "Type: language":
            in_language_block = True
        elif line.startswith("Subtag: "):
            subtag = line[8:].strip()
        elif line == "Scope: collection":
            is_collection = True
    return frozenset(codes)


_IANA_COLLECTION_CODES: frozenset[str] = _build_iana_collection_codes()


@lru_cache(maxsize=512)
def _invalid_bcp47(lang: str) -> bool:
    """True if lang should be normalized to 'und': invalid BCP 47 or IANA collection."""
    try:
        return not langcodes.tag_is_valid(lang) or lang in _IANA_COLLECTION_CODES
    except Exception:
        return True


# A part of a normalized tag becomes a LOC ISO 639-2 IRI in graph/lang-title only
# if it looks like a language tag; "gerger", "Swedish", "Latein" do not.
_LANG_TAG_SEP_RE  = re.compile(r"[\s/,]+")
_LANG_TAG_PART_RE = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$")


def collect_lang_codes(
    lang: str,
    lang_coll: set[str],
    lang_invalid: Counter[str] | None = None,
) -> None:
    """Add the primary subtags of a normalized literal tag to lang_coll.

    The tag is split on whitespace, "/" and ","; "grc lat" and "ita/eng" give two
    codes, "de de" one. Parts that are not well-formed tags are dropped and counted
    in lang_invalid (part → occurrences), if given.
    """
    for part in _LANG_TAG_SEP_RE.split(lang):
        if not part:
            continue
        if _LANG_TAG_PART_RE.match(part):
            lang_coll.add(part.split("-", 1)[0])
        elif lang_invalid is not None:
            lang_invalid[part] += 1


# Blank inside a URI value (sprint-01 draft 43, quality row CORTEX-08 space in URI): rules R1–R7, first match
# wins, one run-stats counter per rule. Two absolute URIs with a blank between them stay two values
# (CORTEX-05 concatenated URIs).
URI_BLANK_RULES = (
    "uri_blank_r1_id_repeated",      # …/gnd/118621041 118621041 → …/gnd/118621041
    "uri_blank_r2_gnd_prefix_id",    # …/gnd/GND 119264218 → …/gnd/119264218
    "uri_blank_r3_gnd_id_joined",    # …/gnd/12 37702739 → …/gnd/1237702739
    "uri_blank_r4_gnd_two_ids",      # …/gnd/119398907 17428277X → two GND IRIs
    "uri_blank_r5_gnd_text_dropped",  # …/gnd/118560093 (Person K) → …/gnd/118560093
    "uri_blank_r6_note_dropped",     # https://doi.org/… (doi) → https://doi.org/…
    "uri_blank_r7_escaped",          # …/lido/18 Tf 3 → …/lido/18%20Tf%203
)
_ABSOLUTE_PREFIXES = ("http://", "https://", "urn:")
_GND_PREFIX_RE = re.compile(r"^(https?://d-nb\.info/gnd/)(.*)$")
_GND_ID_RE = re.compile(r"[0-9X-]+")
_NOTE_RE = re.compile(r"\([^()]*\)")
_TOKEN_RE = re.compile(r"\S+")


def _repair_blank(head: str, rest: list[str], segment: str, ctr: Counter[str] | None) -> list[str]:
    """Apply R1–R7 to one web link (head) followed by parts that are not absolute URIs."""
    def hit(rule: int, values: list[str]) -> list[str]:
        if ctr is not None:
            ctr[URI_BLANK_RULES[rule - 1]] += 1
        return values

    if len(rest) == 1 and head.endswith("/" + rest[0]):
        return hit(1, [head])
    gnd = _GND_PREFIX_RE.match(head)
    if gnd:
        prefix, gnd_id = gnd.groups()
        valid = bool(_GND_ID_RE.fullmatch(gnd_id))
        if not valid and _GND_ID_RE.fullmatch(rest[-1]):
            return hit(2, [prefix + rest[-1]])
        if valid and len(gnd_id) < 7 and len(rest) == 1 and _GND_ID_RE.fullmatch(gnd_id + rest[0]):
            return hit(3, [prefix + gnd_id + rest[0]])
        if valid and len(rest) == 1 and _GND_ID_RE.fullmatch(rest[0]):
            return hit(4, [head, prefix + rest[0]])
        if valid:
            return hit(5, [head])
    if _NOTE_RE.fullmatch(" ".join(rest)):
        return hit(6, [head])
    # other whitespace (tab, newline) is left to _sanitize_iri
    return hit(7, [segment.replace(" ", "%20")])


def split_uri_value(raw: str, ctr: Counter[str] | None = None) -> list[str]:
    """Split a URI value (about or resource) into its URIs, repairing a blank inside a URI (R1–R7).

    Leading parts that are not absolute URIs (bare node IDs) stay separate values, as before. Each
    absolute URI starts a segment; the parts after it up to the next absolute URI are the rest of a
    broken URI and are repaired with the first matching rule. Values are returned unsanitised.
    """
    text = raw.strip()
    tokens = list(_TOKEN_RE.finditer(text))
    if len(tokens) <= 1:
        return [text] if text else []
    out: list[str] = []
    i = 0
    while i < len(tokens) and not tokens[i].group().startswith(_ABSOLUTE_PREFIXES):
        out.append(tokens[i].group())
        i += 1
    while i < len(tokens):
        j = i + 1
        while j < len(tokens) and not tokens[j].group().startswith(_ABSOLUTE_PREFIXES):
            j += 1
        head = tokens[i].group()
        if j == i + 1:
            out.append(head)
        else:
            segment = text[tokens[i].start():tokens[j - 1].end()]
            out.extend(_repair_blank(head, [t.group() for t in tokens[i + 1:j]], segment, ctr))
        i = j
    return out


VIEW_FIELD_STATS = ("view_edition", "view_part_of")
VIEW_FIELD_KEYS = ("records", "values", "empty_skipped")


def nest_view_field_counts(ctr: Counter[str]) -> dict[str, dict[str, int]]:
    """Run-stats form of the view-field counters (draft 51): {stats key: {counter: n}} from "<stats key>/<counter>"
    entries, every key present, zeros included."""
    return {stat: {key: ctr[f"{stat}/{key}"] for key in VIEW_FIELD_KEYS} for stat in VIEW_FIELD_STATS}


TIMESPAN_KEYS = ("link_dangling", "link_dangling_origin", "nodes_written", "nodes_photography", "node_empty",
                 "obj_id_invalid")


def nest_timespan_counts(ctr: Counter[str]) -> dict:
    """Run-stats form of the time-span counters (drafts 25 and 50): the flat keys, always present, plus
    by_sector {sector: {key: n}} from the "by_sector/<sector>/<key>" entries."""
    out: dict = {key: ctr[key] for key in TIMESPAN_KEYS}
    by_sector: dict[str, dict[str, int]] = {}
    for key, n in sorted(ctr.items()):
        if key.startswith("by_sector/"):
            sector, name = key[len("by_sector/"):].rsplit("/", 1)  # the sector may be an IRI with "/"
            by_sector.setdefault(sector, {})[name] = n
    out["by_sector"] = by_sector
    return out


def nest_event_type_view_counts(ctr: Counter[str]) -> dict[str, Any]:
    """Run-stats form of the event-type-from-view counters (draft 45): the flat EVENT_TYPE_VIEW_KEYS, always
    present, plus by_type {notation: n} from the "by_type/<notation>" entries."""
    out: dict[str, Any] = {key: ctr[key] for key in EVENT_TYPE_VIEW_KEYS}
    out["by_type"] = {key[len("by_type/"):]: n for key, n in sorted(ctr.items()) if key.startswith("by_type/")}
    return out


def has_text_with_resource(val: object) -> bool:
    """True for a value with a resource and a $ that is non-empty after trimming (draft 42 rule 2)."""
    if not isinstance(val, dict) or not val.get("resource"):
        return False
    text = val.get("$")
    return bool(text) and bool(str(text).strip())


def _text_literal(val: dict, lang_coll: set[str] | None, lang_invalid: Counter[str] | None) -> list[str]:
    """The literal of a value's $ with its language tag, as for a text-only value; [] for an empty $."""
    text = val.get("$", "")
    if not text:
        return []
    escaped = _escape_literal(str(text))
    lang = val.get("lang")
    if lang:
        lang = str(lang).strip()
    if lang and _invalid_bcp47(lang):
        if lang_coll is not None:
            collect_lang_codes(lang, lang_coll, lang_invalid)
        lang = "und"
    if lang:
        return [f'"{escaped}"@{lang}']
    return [f'"{escaped}"']


def value_to_nt_obj(
    val: object,
    sani_ctr: Counter | None = None,
    lang_coll: set[str] | None = None,
    lang_invalid: Counter[str] | None = None,
    keep_text: bool = False,
) -> list[str]:
    """Convert a JSONL field value to a list of N-Triples object strings.

    Handles all value shapes produced by the DDB EDM JSONL:
      None / ""                    → []
      str (non-empty)              → ['"escaped"']
      list                         → recurse and flatten
      {"resource": IRI}            → ["<IRI>"] (IRI percent-encoded if unsafe chars present)
      {"lang": L, "$": T}          → ['"T"@L']
      {"lang": null, "$": T}       → ['"T"']
      {"resource": null, "$": ""}  → []

    sani_ctr: if provided, incremented once per IRI that required sanitisation.
    lang_coll: if provided, receives the well-formed primary subtags of tags that
        were normalized to "und" (see collect_lang_codes).
    lang_invalid: if provided, counts the parts of normalized tags that were dropped.
    keep_text: if True, a value with a resource and a $ that is non-empty after trimming also gives the
        literal of its $, after the IRI(s) (draft 42, graph/ddbedm passthrough only); default off.
    """
    if val is None:
        return []
    if isinstance(val, str):
        return [f'"{_escape_literal(val)}"'] if val else []
    if isinstance(val, list):
        result = []
        for item in val:
            result.extend(value_to_nt_obj(item, sani_ctr, lang_coll, lang_invalid, keep_text))
        return result
    if isinstance(val, dict):
        resource = val.get("resource")
        if resource:
            parts = split_uri_value(resource, sani_ctr)  # several URIs, or one broken by a blank (draft 43)
            result = []
            for uri in parts:
                sanitized = _sanitize_iri(uri)
                if sani_ctr is not None and sanitized != uri:
                    sani_ctr["uri_sanitized"] += 1
                result.append(f"<{sanitized}>")
            if sani_ctr is not None and len(parts) > 1:
                sani_ctr["uri_split"] += len(parts)
            if keep_text and has_text_with_resource(val):
                result.extend(_text_literal(val, lang_coll, lang_invalid))
            return result
        return _text_literal(val, lang_coll, lang_invalid)
    return []


def coord_to_nt_obj(
    val: object,
    datatype: str,
    ctr: Counter[str] | None = None,
    limit: float | None = None,
) -> list[str]:
    """Convert a coordinate value (lat/long/alt) to typed N-Triples literals.

    Value shapes: JSON number, numeric string, {"$": value}, or a list of these.
    The literal keeps the source's lexical form (repr of the parsed number, or the
    trimmed string); a single decimal comma becomes a point.
    None / "" → [] without a count. Booleans, NaN, infinities, IRIs ({"resource": …})
    and non-numeric strings are skipped and counted as ctr["coord_invalid"]. Values whose absolute
    value exceeds limit are emitted as delivered and counted as ctr["coord_out_of_range"].
    """
    if val is None:
        return []
    if isinstance(val, list):
        result: list[str] = []
        for item in val:
            result.extend(coord_to_nt_obj(item, datatype, ctr, limit))
        return result
    if isinstance(val, dict) and not val.get("resource"):
        return coord_to_nt_obj(val.get("$"), datatype, ctr, limit)

    lexical: str | None = None
    if isinstance(val, (bool, dict)):
        lexical = None
    elif isinstance(val, (int, float)):
        lexical = repr(val) if math.isfinite(val) else None
    elif isinstance(val, str):
        text = val.strip()
        if not text:
            return []
        if text.count(",") == 1 and "." not in text:
            text = text.replace(",", ".")
        lexical = text if _NUMERIC_RE.fullmatch(text) else None

    if lexical is None:
        if ctr is not None:
            ctr["coord_invalid"] += 1
        return []
    if limit is not None and abs(float(lexical)) > limit and ctr is not None:
        ctr["coord_out_of_range"] += 1
    return [f'"{lexical}"^^<{datatype}>']


def normalize_date(s: str) -> list[str]:
    """Normalise a dc:date string to ISO 8601.

    8-digit compact YYYYMMDD → YYYY-MM-DD.
    ISO interval begin/end → [begin, end].
    All other values returned unchanged.
    """
    s = s.strip()
    if "/" in s:
        parts = s.split("/", 1)
        return [normalize_date(p)[0] for p in parts]
    if len(s) == 8 and s.isdigit():
        return [f"{s[:4]}-{s[4:6]}-{s[6:]}"]
    return [s]


def build_bare_id_index(rdf: dict, obj_id: str | None = None) -> dict[str, str]:
    """Map bare about IDs → expanded URIs for every entity in the record (D27).

    obj_id scopes Event IDs (mint_bare_id). An ID that is the about of an Event and of another class
    maps to the Event IRI, whatever the JSON order (draft 08 rule 2).
    """
    index: dict[str, str] = {}
    event_ids: set[str] = set()
    for entity_type, entities in rdf.items():
        for entity in coerce_list(entities):
            if not isinstance(entity, dict):
                continue
            raw_about = (entity.get("about") or "").strip()
            for part in split_uri_value(raw_about):  # the rest of a broken URI is not an ID (draft 43)
                if not part or part.startswith(("http", "urn")):
                    continue
                if entity_type == "Event":
                    event_ids.add(part)
                elif part in event_ids:
                    continue
                index[part] = mint_bare_id(entity_type, _sanitize_iri(part), obj_id)
    return index


def resource_uris(
    resource_raw: str,
    bare_id_to_uri: dict[str, str] | None = None,
    entity_class: str = "Agent",
) -> list[str]:
    """Expand, sanitize, and split all URIs from a (possibly multi-value) resource string.

    Steps: (1) split on whitespace; (2) expand bare IDs via index or mint_bare_id fallback;
    (3) percent-encode unsafe characters. Returns [] for empty input.
    """
    if not resource_raw:
        return []
    _bare = bare_id_to_uri or {}
    result = []
    for uri in resource_raw.split():
        if not uri.startswith(("http", "urn")):
            uri = _bare.get(uri) or mint_bare_id(entity_class, uri)
        result.append(_sanitize_iri(uri))
    return result


def expand_obj_nt(obj_nt: str, bare_id_to_uri: dict[str, str]) -> str:
    """Resolve a bare-ID IRI object <ID> via the index; return unchanged otherwise."""
    if obj_nt.startswith("<") and obj_nt.endswith(">"):
        inner = obj_nt[1:-1]
        if not inner.startswith(("http", "urn")):
            resolved = bare_id_to_uri.get(inner)
            if resolved:
                return f"<{resolved}>"
    return obj_nt


# ─── graph/mocho node IRIs for bare internal IDs (Decision 31, draft 18) ─────────────────────────────────────
# graph/ddbedm keeps mint_bare_id / build_bare_id_index (urn:ddbedm:<id>); these helpers are for graph/mocho only.

MOCHO_NODE_SEGMENTS = {"Agent": "agent", "Place": "place", "Concept": "concept", "PhysicalThing": "physicalthing"}
# First class wins when one bare ID is the about of two classes in a record.
MOCHO_CLASS_ORDER = ("ProvidedCHO", "Agent", "Place", "Concept", "PhysicalThing",
                     "TimeSpan", "Event", "WebResource", "Aggregation")
MOCHO_IRI_KEYS = (
    "minted_agent", "minted_place", "minted_concept", "minted_physicalthing",
    "unindexed", "dropped_source", "dropped_thumbnail", "dropped_other", "dropped_unindexed",
    "id_collision", "pt_cho_linked", "pt_cho_self",
    "current_location_dangling", "current_location_text",   # draft 29
)


def is_bare_id(value: str) -> bool:
    """True for a value with no http/urn scheme, i.e. a DDB-internal ID such as a 32-char hash."""
    return bool(value) and not value.startswith(("http", "urn"))


def is_dangling_id(part: str, known: set[str] | dict[str, str]) -> bool:
    """A bare ID (no http/urn scheme) that is the about of no node of the record (draft 29 rule 1)."""
    return is_bare_id(part) and part not in known


def mint_mocho_node(entity_class: str, raw_id: str) -> str | None:
    """graph/mocho term for a bare ID of a class (Decision 31): GeMeA node IRI, DDB item URL, or None.

    Agent, Place, Concept, PhysicalThing → <GEMEA_BASE><segment>/<id>; ProvidedCHO → DDB item URL (as
    Decision 27); every other class (TimeSpan, Event, WebResource, Aggregation) has no IRI → None.
    Full URIs and URNs are returned unchanged.
    """
    if not is_bare_id(raw_id):
        return raw_id
    segment = MOCHO_NODE_SEGMENTS.get(entity_class)
    if segment:
        return f"{GEMEA_BASE}{segment}/{raw_id}"
    if entity_class == "ProvidedCHO":
        return DDB_ITEM_BASE + raw_id
    return None


@dataclass
class MochoIndex:
    """The record's bare IDs for graph/mocho: term per ID, IDs without an IRI, and provenance targets."""

    terms: dict[str, str] = field(default_factory=dict)      # bare ID → graph/mocho IRI
    classes: dict[str, str] = field(default_factory=dict)    # bare ID → entity class (first in MOCHO_CLASS_ORDER)
    no_iri: set[str] = field(default_factory=set)            # bare IDs of classes without an IRI
    derived: dict[str, str] = field(default_factory=dict)    # GeMeA node IRI → its urn:ddbedm: IRI
    pt_linked: set[str] = field(default_factory=set)         # CHO IRIs taken from the PhysicalThing → CHO table
    collisions: int = 0


def build_mocho_id_index(rdf: dict, pt_cho_links: dict[str, str] | None = None) -> MochoIndex:
    """Index every bare about ID of the record for graph/mocho (draft 18 §2).

    Same splitting as build_bare_id_index. A PhysicalThing ID linked in pt_cho_links (physicalthing_id →
    cho_id) takes the CHO IRI <GEMEA_BASE><cho_id>. derived maps each GeMeA node IRI to the urn:ddbedm:
    subject graph/ddbedm writes for the same about, for prov:wasDerivedFrom.
    """
    index = MochoIndex()
    links = pt_cho_links or {}
    order = list(MOCHO_CLASS_ORDER) + [cls for cls in rdf if cls not in MOCHO_CLASS_ORDER]
    for entity_class in order:
        for entity in coerce_list(rdf.get(entity_class)):
            if not isinstance(entity, dict):
                continue
            for part in split_uri_value((entity.get("about") or "").strip()):
                if not is_bare_id(part):
                    continue
                if part in index.classes:
                    if index.classes[part] != entity_class:
                        index.collisions += 1
                    continue
                index.classes[part] = entity_class
                raw_id = _sanitize_iri(part)
                if entity_class == "PhysicalThing" and raw_id in links:
                    term: str | None = mint_cho_uri(links[raw_id])
                    index.pt_linked.add(term)
                else:
                    term = mint_mocho_node(entity_class, raw_id)
                if term is None:
                    index.no_iri.add(part)
                    continue
                index.terms[part] = term
                if term.startswith(GEMEA_BASE):
                    index.derived[term] = mint_bare_id(entity_class, raw_id)
    return index


def mocho_resource_uris(
    resource_raw: str, index: MochoIndex, slot_class: str, ctr: Counter[str],
) -> list[str]:
    """resource_uris for graph/mocho: bare IDs take their mocho term (draft 18 §2).

    An ID of a class without an IRI is dropped (dropped_other); a dangling ID (no about in the record) is
    minted by the slot's class and counted unindexed.
    """
    result = []
    for uri in resource_raw.split():
        if is_bare_id(uri):
            if uri in index.no_iri:
                ctr["dropped_other"] += 1
                continue
            term = index.terms.get(uri)
            if term is None:
                ctr["unindexed"] += 1
                term = mint_mocho_node(slot_class, uri) or uri
            uri = term
        result.append(_sanitize_iri(uri))
    return result


def expand_mocho_obj_nt(obj_nt: str, index: MochoIndex, ctr: Counter[str]) -> str | None:
    """expand_obj_nt for graph/mocho: a bare-ID IRI object becomes its mocho term, or None (drop, counted)."""
    if not (obj_nt.startswith("<") and obj_nt.endswith(">")):
        return obj_nt
    inner = obj_nt[1:-1]
    if not is_bare_id(inner):
        return obj_nt
    if inner in index.terms:
        return f"<{index.terms[inner]}>"
    ctr["dropped_other" if inner in index.no_iri else "dropped_unindexed"] += 1
    return None


def is_ddb_or_gnd(uri: str) -> bool:
    """True if URI is a DDB organization or GND authority URI."""
    return uri.startswith((
        "http://www.deutsche-digitale-bibliothek.de/organization/",
        "http://d-nb.info/gnd/",
        "https://d-nb.info/gnd/",
    ))


def resolve_agent(
    resource: str,
    agents_index: dict[str, AgentDict],
) -> AgentDict | None:
    """The Agent dict of a creator/contributor resource, or None.

    By URI only: a name is matched before emission (agent_resolution, draft 34 rule 7).
    """
    if resource and resource in agents_index:
        return agents_index[resource]
    # emit_mocho_triples keys GND agents by their https form (tgdk-D26); a link in http form still resolves
    if resource and canonical_gnd(resource) in agents_index:
        return agents_index[canonical_gnd(resource)]
    return None


def _extract_mediatype_sector(concepts: object) -> tuple[list[str], str]:
    """Return (every medientyp IRI in node order, without duplicates; sector IRI or "any") from the Concepts.

    cls-D52 decisions 28-29: all media types are kept (the caller writes each one); dispatch_mediatype()
    picks the one the class dispatch uses.
    """
    mediatypes: list[str] = []
    sector    = "any"
    for c in coerce_list(concepts):
        if not isinstance(c, dict):
            continue
        about = c.get("about") or ""
        if about.startswith(_MEDIATYPE_PREFIX):
            if about not in mediatypes:
                mediatypes.append(about)
        elif about.startswith(_SECTOR_PREFIX):
            sector = about
    return mediatypes, sector


def dispatch_mediatype(mediatypes: list[str]) -> str:
    """The media type the class dispatch uses: first in MEDIATYPE_PRECEDENCE, else the first value, else "any"."""
    for candidate in MEDIATYPE_PRECEDENCE:
        if candidate in mediatypes:
            return candidate
    return mediatypes[0] if mediatypes else "any"


def _object_id_from_about(about: object) -> str | None:
    """The 32-char object ID of a ProvidedCHO about: the bare ID (D27) or the last path segment."""
    if not isinstance(about, str) or not about:
        return None
    if len(about) == 32 and not about.startswith("http"):
        return about
    obj_id = about.rstrip("/").rsplit("/", 1)[-1]
    return obj_id if len(obj_id) == 32 else None


def object_id_from_rdf(rdf: object) -> str | None:
    """Object ID from edm.RDF's ProvidedCHO about; a list CHO gives its first entry's (draft 08)."""
    if not isinstance(rdf, dict):
        return None
    cho = rdf.get("ProvidedCHO")
    if isinstance(cho, list):
        cho = cho[0] if cho else None
    if not isinstance(cho, dict):
        return None
    return _object_id_from_about(cho.get("about"))


def get_object_id(record: dict) -> str | None:
    """Extract 32-char object ID from ProvidedCHO.about URI. Returns None on failure.

    A list ProvidedCHO still gives None here (the record is not transformed, as before draft 08);
    object_id_from_rdf accepts it.
    """
    try:
        about = record["edm"]["RDF"]["ProvidedCHO"]["about"]
    except (KeyError, TypeError):
        return None
    return _object_id_from_about(about)
