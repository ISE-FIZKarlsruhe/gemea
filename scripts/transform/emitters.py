"""Triple emitters: ddbedm passthrough, mocho alignment, PROV-O, and werk_staging."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .agent_resolution import (
    CONTRIBUTOR_EVENT_KEYS,
    RESOLVED_KEY,
    is_link_target,
    link_key,
)
from .agent_roles import ROLE_KEY, RoleCtx, p0_is_replaced, role_preds
from .constants import (
    _CLASS_WEMI,
    _CONTRIBUTOR_COL,
    _COORD_LIMIT,
    _DDBEDM_EXTRA_PROP,
    _DDBEDM_PROP,
    _DDBEDM_SKIP,
    _DDBEDM_TYPED_LITERAL,
    _EDM_ENTITY_TYPES,
    _HTYPE_PREFIX,
    _MOCHO_SKIP,
    _NEW_NS,
    _PLACE_COL,
    ARCHIVAL_HTYPES,
    DC_AGENT_IRI_TARGET,
    DC_CONTRIBUTOR,
    DC_DESCRIPTION,
    DC_ID,
    DC_SUBJECT,
    DC_TITLE,
    DCAT_DATASET,
    DCTERMS_CONFORMS_TO,
    DCTERMS_CREATOR,
    DCTERMS_ID,
    DCTERMS_IS_PART_OF,
    DCTERMS_REF,
    DCTERMS_RIGHTS,
    DCTERMS_SOURCE,
    DCTERMS_SUBJECT,
    DCTERMS_TYPE,
    DDB_API_BASE,
    DDB_BASE,
    DDB_ITEM_BASE,
    DDBEDM_NS,
    EDM_BEGIN,
    EDM_END,
    EDM_HAS_TYPE,
    EDM_NS,
    EDM_TIMESPAN,
    FOAF_NAME,
    FOAF_ORG,
    FOAF_THUMBNAIL,
    GEMEA_BASE,
    GND_KULTURERBE,
    GRAPH_DDBEDM,
    GRAPH_MOCHO,
    HTYPE_SECTORS,
    LIDO_ORIGIN_EVENT_TYPES,
    LIDO_PHOTOGRAPHY,
    LIDO_UNKNOWN_EVENT_TYPES,
    MOCHO_AGENT,
    MOCHO_HAS_TIMESPAN,
    MOCHO_HIERARCHY_TYPE,
    MOCHO_NS,
    OWL_SAMEAS,
    OWL_VERSION_INFO,
    PROV_AGENT,
    PROV_ATTRIBUTED,
    PROV_DERIVED,
    PROV_ENTITY,
    PROV_GEN_TIME,
    PROV_GRAPH_LEVEL_KEY,
    PROV_ON_BEHALF,
    PROV_SW_AGENT,
    RDA_ELEMENT_RE,
    RDF_TYPE,
    RDFS_LABEL,
    RICO_HAS_RST,
    RICO_IS_DIRECTLY_INCLUDED_IN,
    SCHEMA_URL,
    SUBJECT_KEYS,
    VIEW_FIELD_EREIGNIS,
    VIEW_FIELD_PROPS,
    XSD_ANYURI,
    XSD_DATETIME,
    AgentDict,
    NQList,
    NQuad,
    PropAlign,
)
from .utils import (
    _IRI_UNSAFE_RE,
    MOCHO_IRI_KEYS,
    MOCHO_NODE_SEGMENTS,
    URI_BLANK_RULES,
    MochoIndex,
    SchemaTokens,
    _escape_literal,
    _sanitize_iri,
    _to_curie,
    build_bare_id_index,
    build_mocho_id_index,
    canonical_gnd,
    canonical_gnd_line,
    coerce_list,
    coord_to_nt_obj,
    expand_mocho_obj_nt,
    expand_obj_nt,
    has_text_with_resource,
    is_bare_id,
    is_dangling_id,
    is_ddb_or_gnd,
    is_safe_absolute_iri,
    isil_triples,
    make_nq,
    mint_bare_id,
    mint_mocho_node,
    mocho_resource_uris,
    normalize_date,
    object_id_from_rdf,
    resolve_agent,
    split_uri_value,
    value_to_nt_obj,
)
from .werk_groups import GROUP_CLASSES, type_group

# Entity types whose descriptive triples are deduplicated across records/runs via the
# emitted dict (uri → entity_type).  ProvidedCHO, Aggregation and WebResource are excluded. ProvidedCHO and
# Aggregation are one per record; WebResource IDs and URIs can recur across records (90 recurring internal
# WebResource IDs in Goethe-Faust), but their nodes are not deduplicated.
_DEDUP_ENTITY_TYPES: dict[str, str] = {
    "Agent":    "edm_agent",
    "Place":    "edm_place",
    "Concept":  "skos_concept",
    "TimeSpan": "edm_timespan",
}


def _has_value(val: object) -> bool:
    """True when val holds anything beyond None, empty strings and empty containers."""
    if val is None:
        return False
    if isinstance(val, str):
        return bool(val.strip())
    if isinstance(val, list):
        return any(_has_value(v) for v in val)
    if isinstance(val, dict):
        return any(_has_value(v) for v in val.values())
    return True


def _fallback_nt_objs(
    item: object,
    sani_ctr: Counter[str],
    lang_coll: set[str] | None,
    lang_invalid: Counter[str] | None,
) -> list[str]:
    """N-Triples objects for one value of an unmapped key; scalars become plain literals."""
    if isinstance(item, bool):
        return ['"true"' if item else '"false"']
    if isinstance(item, (int, float)):
        return [f'"{_escape_literal(str(item))}"']
    if isinstance(item, list):
        return [o for sub in item for o in _fallback_nt_objs(sub, sani_ctr, lang_coll, lang_invalid)]
    return value_to_nt_obj(item, sani_ctr, lang_coll, lang_invalid, keep_text=True)   # draft 42


def _count_text_with_resource(val: object) -> int:
    """Values with a resource and a kept $ text in one key's value (draft 42), nested lists included."""
    if isinstance(val, list):
        return sum(_count_text_with_resource(item) for item in val)
    return int(has_text_with_resource(val))


def _emit_fallback(
    lines: NQList,
    subj_nt: str,
    entity_type: str,
    key: str,
    val: object,
    graph_iri: str,
    bare_id_to_uri: dict[str, str],
    pred_ctr: Counter[str],
    sani_ctr: Counter[str],
    lang_coll: set[str] | None,
    lang_invalid: Counter[str] | None,
    unmapped: Counter[str] | None,
    unemittable: Counter[str] | None,
) -> None:
    """Emit an unmapped key under DDBEDM_NS + key and count it (gemea #14)."""
    pred_iri = _sanitize_iri(DDBEDM_NS + key)
    pred_nt  = f"<{pred_iri}>"
    curie    = _to_curie(pred_iri)
    name     = f"{entity_type}.{key}"
    for item in (val if isinstance(val, list) else [val]):
        objs = _fallback_nt_objs(item, sani_ctr, lang_coll, lang_invalid)
        if not objs:
            if unemittable is not None and _has_value(item):
                unemittable[name] += 1
            continue
        for obj_nt in objs:
            lines.append(make_nq(subj_nt, pred_nt,
                                 expand_obj_nt(obj_nt, bare_id_to_uri), graph_iri))
            pred_ctr[curie] += 1
            if unmapped is not None:
                unmapped[name] += 1


# draft 29: keys whose IRI objects without a node in the record are dropped in graph/ddbedm
_DDBEDM_DROP_DANGLING = {("ProvidedCHO", "currentLocation")}
RDAI_P40162_DATATYPE = "http://rdaregistry.info/Elements/i/datatype/P40162"   # rdai:P40162 "has location of item"


def emit_ddbedm_triples(
    rdf: dict,
    graph_iri: str,
    lang_coll: set[str] | None = None,
    emitted: dict[str, str] | None = None,
    lang_invalid: Counter[str] | None = None,
    unmapped: Counter[str] | None = None,
    unemittable: Counter[str] | None = None,
    subject_extra: Counter[str] | None = None,
    text_kept: Counter[str] | None = None,
    obj_id: str | None = None,
) -> tuple[NQList, Counter, Counter, Counter]:
    """Emit verbatim EDM passthrough triples for all entity types in rdf (§6.1).

    Subject: first URI in entity['about']; owl:sameAs emitted for any additional URIs. A blank inside a
    URI is repaired first (split_uri_value, draft 43), so the rest of a broken URI gives no owl:sameAs.
    Includes mt007 records.
    Place coordinates (_DDBEDM_TYPED_LITERAL) become typed literals via coord_to_nt_obj.
    Predicate: _DDBEDM_PROP, then _DDBEDM_EXTRA_PROP, else the fallback DDBEDM_NS + key (gemea #14).
    lang_invalid: if provided, counts dropped parts of normalized language tags.
    unmapped: if provided, counts fallback triples per "<EntityType>.<key>".
    unemittable: if provided, counts fallback values that yield no object (e.g. nested dicts)
        per "<EntityType>.<key>".
    subject_extra: if provided, counts dcTermSubject objects (never emitted, _DDBEDM_SKIP) that
        are not among the dcTermsSubject objects of the same entity, keyed by the object.
    A value with a resource and a non-blank $ gives its IRI(s) and the $ literal on the same predicate
    (draft 42); text_kept, if provided, counts such values per "<EntityType>.<key>".
    obj_id: the record's object ID, which scopes bare Event IRIs to urn:ddbedm:<obj_id>:<event-id>, links
        included (draft 08); None takes it from the ProvidedCHO about (object_id_from_rdf), and a record
        without one keeps urn:ddbedm:<event-id>.
    Returns (lines, class_ctr, pred_ctr, sani_ctr) where sani_ctr tracks
    uri_sanitized, uri_split, uri_about_split, coord_invalid, coord_out_of_range and the
    URI_BLANK_RULES counts.
    """
    lines:     NQList  = []
    class_ctr: Counter = Counter()
    pred_ctr:  Counter = Counter()
    sani_ctr:  Counter = Counter()
    if obj_id is None:
        obj_id = object_id_from_rdf(rdf)
    bare_id_to_uri = build_bare_id_index(rdf, obj_id)
    for entity_type, entities in rdf.items():
        edm_class = _EDM_ENTITY_TYPES.get(entity_type)
        for entity in coerce_list(entities):
            if not isinstance(entity, dict):
                continue
            raw_about = (entity.get("about") or "").strip()
            if not raw_about:
                continue
            about_parts = split_uri_value(raw_about, sani_ctr)
            subj_uri = mint_bare_id(entity_type, _sanitize_iri(about_parts[0]), obj_id)
            subj_nt  = f"<{subj_uri}>"
            if emitted is not None and entity_type in _DEDUP_ENTITY_TYPES:
                if subj_uri in emitted:
                    continue
                emitted[subj_uri] = _DEDUP_ENTITY_TYPES[entity_type]
            if len(about_parts) > 1:
                sani_ctr["uri_about_split"] += len(about_parts) - 1
                for alt in about_parts[1:]:
                    lines.append(make_nq(subj_nt, f"<{OWL_SAMEAS}>",
                                         f"<{_sanitize_iri(alt)}>", graph_iri))
            if edm_class:
                lines.append(make_nq(subj_nt, f"<{RDF_TYPE}>", f"<{edm_class}>", graph_iri))
                class_ctr[_to_curie(edm_class)] += 1
            if subject_extra is not None and "dcTermSubject" in entity:
                known = {expand_obj_nt(o, bare_id_to_uri)
                         for o in value_to_nt_obj(entity.get("dcTermsSubject"))}
                for obj_nt in value_to_nt_obj(entity["dcTermSubject"]):
                    obj_nt = expand_obj_nt(obj_nt, bare_id_to_uri)
                    if obj_nt not in known:
                        subject_extra[obj_nt] += 1
            for key, val in entity.items():
                if key in _DDBEDM_SKIP:
                    continue
                pred_iri = _DDBEDM_PROP.get(key) or _DDBEDM_EXTRA_PROP.get(key)
                datatype = _DDBEDM_TYPED_LITERAL.get((entity_type, key)) if pred_iri else None
                if text_kept is not None and not datatype:
                    n_kept = _count_text_with_resource(val)
                    if n_kept:
                        text_kept[f"{entity_type}.{key}"] += n_kept
                if not pred_iri:
                    _emit_fallback(
                        lines, subj_nt, entity_type, key, val, graph_iri, bare_id_to_uri,
                        pred_ctr, sani_ctr, lang_coll, lang_invalid, unmapped, unemittable,
                    )
                    continue
                pred_nt = f"<{pred_iri}>"
                curie   = _to_curie(pred_iri)
                objs = (coord_to_nt_obj(val, datatype, sani_ctr, _COORD_LIMIT.get(key))
                        if datatype else value_to_nt_obj(val, sani_ctr, lang_coll, lang_invalid, keep_text=True))
                drop_dangling = (entity_type, key) in _DDBEDM_DROP_DANGLING
                for obj_nt in objs:
                    obj_nt = expand_obj_nt(obj_nt, bare_id_to_uri)
                    if drop_dangling and obj_nt.startswith("<") and is_bare_id(obj_nt[1:-1]):
                        continue   # names no node of the record: no relative IRI (draft 29 rule 2)
                    lines.append(make_nq(subj_nt, pred_nt, obj_nt, graph_iri))
                    pred_ctr[curie] += 1
    return lines, class_ctr, pred_ctr, sani_ctr


_HREF_RE = re.compile(r"^/?items/[^/]+/source/record$")

# the shared facts of draft 39 rule 8: (subject, kind, value) rows in prescan, lines in a single-process run
ProvFact = tuple[str, str, str]
_FACT_PRED = {"src_part": DCTERMS_IS_PART_OF, "src_conforms": DCTERMS_CONFORMS_TO, "ds_type": DCTERMS_TYPE}
_FACT_MULTI = {"src_part": ("#isPartOf", "prov_source_multi_dataset"), "ds_type": ("#type", "prov_dataset_multi_type")}
_FACT_KEY_PART = {"src_part": "#isPartOf#", "src_conforms": "#conformsTo#", "ds_type": "#type#"}


def prov_fact_line(subject: str, kind: str, value: str, graph_iri: str) -> NQuad:
    """The N-Quads line of one shared fact (draft 39 rule 8); both writers use it."""
    if kind == "src_type":
        return make_nq(f"<{subject}>", f"<{RDF_TYPE}>", f"<{PROV_ENTITY}>", graph_iri)
    return make_nq(f"<{subject}>", f"<{_FACT_PRED[kind]}>", f"<{value}>", graph_iri)


def prov_graph_level_lines(graph_iri: str) -> NQList:
    """The two graph-level lines (cls-D52 decision 25), written once per run (draft 39 rule 7)."""
    return [
        make_nq(f"<{GRAPH_DDBEDM}>", f"<{DCTERMS_SUBJECT}>", f"<{GND_KULTURERBE}>", graph_iri),
        make_nq(f"<{GRAPH_MOCHO}>", f"<{PROV_DERIVED}>", f"<{GRAPH_DDBEDM}>", graph_iri),
    ]


def xslt_lines(xslt_uri: str, label_prefix: str, map_ver: str, graph_iri: str) -> NQList:
    """The XSLT SoftwareAgent node (draft 39 rule 4); both writers use it."""
    xslt_nt = f"<{xslt_uri}>"
    return [
        make_nq(xslt_nt, f"<{RDF_TYPE}>", f"<{PROV_SW_AGENT}>", graph_iri),
        make_nq(xslt_nt, f"<{RDFS_LABEL}>", f'"{_escape_literal(f"{label_prefix} {map_ver}")}"', graph_iri),
        make_nq(xslt_nt, f"<{OWL_VERSION_INFO}>", f'"{_escape_literal(map_ver)}"', graph_iri),
        make_nq(xslt_nt, f"<{PROV_ON_BEHALF}>", f"<{DDB_BASE}>", graph_iri),
    ]


def edm_set_lines(set_uri: str, xslt_uri: str, revision: str, ds_uri: str, graph_iri: str) -> NQList:
    """The edm-set node (draft 39 rule 3); both writers use it."""
    set_nt = f"<{set_uri}>"
    return [
        make_nq(set_nt, f"<{RDF_TYPE}>", f"<{PROV_ENTITY}>", graph_iri),
        make_nq(set_nt, f"<{PROV_ATTRIBUTED}>", f"<{xslt_uri}>", graph_iri),
        make_nq(set_nt, f"<{OWL_VERSION_INFO}>", f'"{_escape_literal(revision)}"', graph_iri),
        make_nq(set_nt, f"<{PROV_DERIVED}>", f"<{ds_uri}>", graph_iri),
    ]


@dataclass(frozen=True)
class ProvValues:
    """The stripped values and minted IRIs of one record's graph/prov part (draft 39 rules 1–6)."""

    item_id: str
    dataset_id: str
    dataset_label: str
    revision: str
    ingest_dt: str
    map_ver: str
    provider_name: str
    provider_uri: str
    provider_id: str
    provider_isil: str
    ref_val: str
    src_href: str
    rec_type: str
    token: str
    label_prefix: str
    ds_uri: str
    xslt_uri: str
    set_uri: str
    prov_uri: str
    src_uri: str          # '' when the href is empty or fails the check
    href_skipped: bool    # a non-empty href that failed the check


def prov_values(record: dict[str, Any], tokens: SchemaTokens) -> ProvValues:
    """Read and mint the graph/prov values of a record; prescan stores the same values (rule 8).

    Raises UnknownSourceTypeError for a source type that is not in the token table (rule 4).
    """
    props = record.get("properties") or {}
    prov  = record.get("provider-info") or {}

    def _get(block: dict[str, Any], key: str) -> str:
        value: Any = block.get(key) or ""
        return str(value.strip())   # a non-string value raises, as before draft 39

    src_desc = (record.get("source") or {}).get("description") or {}
    src_ref  = (src_desc.get("record") or {}) if isinstance(src_desc, dict) else {}
    if not isinstance(src_ref, dict):
        src_ref = {}
    dataset_id, map_ver, revision = _get(props, "dataset-id"), _get(props, "mapping-version"), _get(props, "revision-id")
    provider_ddb_id = _get(prov, "provider-ddb-id")
    rec_type = _get(src_ref, "type")
    src_href = _get(src_ref, "href")
    token, label_prefix = tokens.lookup(rec_type)

    src_uri = ""
    if src_href:
        candidate = DDB_API_BASE + src_href.lstrip("/")
        if _HREF_RE.match(src_href) and not _IRI_UNSAFE_RE.search(candidate):
            src_uri = candidate
    ds_seg, ver_seg, rev_seg = _sanitize_iri(dataset_id), _sanitize_iri(map_ver), _sanitize_iri(revision)
    return ProvValues(
        item_id=_get(props, "item-id"), dataset_id=dataset_id, dataset_label=_get(props, "dataset-label"),
        revision=revision, ingest_dt=_get(props, "ingest-date"), map_ver=map_ver,
        provider_name=_get(prov, "provider-name"), provider_uri=_get(prov, "provider-uri"),
        provider_id=_get(prov, "provider-id"), provider_isil=_get(prov, "provider-isil"),
        ref_val=_get(src_ref, "ref"), src_href=src_href, rec_type=rec_type,
        token=token, label_prefix=label_prefix,
        ds_uri=f"urn:ddbedm:dataset:{ds_seg}" if dataset_id else "",
        xslt_uri=f"urn:ddbedm:xslt:{token}:{ver_seg}" if map_ver else "",
        set_uri=(f"urn:ddbedm:edm-set:{ds_seg}:{token}:{ver_seg}:{rev_seg}"
                 if dataset_id and map_ver and revision else ""),
        prov_uri=f"urn:ddbedm:provider:{_sanitize_iri(provider_ddb_id)}" if provider_ddb_id else "",
        src_uri=src_uri, href_skipped=bool(src_href) and not src_uri,
    )


def emit_prov_triples(
    record: dict[str, Any], ddb_cho_uri: str, graph_iri: str, emitted: dict[str, str] | None = None,
    counters: Counter[str] | None = None, *,
    tokens: SchemaTokens, facts_out: list[ProvFact] | None = None, skip_facts: bool = False,
    new_keys: list[str] | None = None,
) -> NQList:
    """Emit graph/prov for one record (D19 items 1–4 and amendment; sprint-01 draft 39).

    Shared nodes (dataset, XSLT, edm-set, DDB, provider, graph-level lines) are written once per key in
    `emitted` (every time when emitted is None); new_keys, if given, receives the keys added here.
    Shared facts (source-record type, isPartOf, conformsTo; Dataset dcterms:type), rule 8:
      default     — written as lines, deduplicated in `emitted` under per-value keys;
      facts_out   — appended to it as (subject, kind, value) rows (prescan), no line;
      skip_facts  — not written (worker with --prov-db).
    counters gets provider_isil_unparsed, prov_iri_skipped_<field> and, in the default mode,
    prov_source_multi_dataset and prov_dataset_multi_type.
    Raises ValueError for facts_out with skip_facts, UnknownSourceTypeError for a type not in `tokens`.
    """
    if facts_out is not None and skip_facts:
        raise ValueError("emit_prov_triples: facts_out and skip_facts=True exclude each other")
    v = prov_values(record, tokens)
    lines: NQList = []

    def _count(name: str) -> None:
        if counters is not None:
            counters[name] += 1

    def _claim(key: str, etype: str) -> bool:
        """True if the shared node under key is to be written now."""
        if emitted is None:
            return True
        if key in emitted:
            return False
        emitted[key] = etype
        if new_keys is not None:
            new_keys.append(key)
        return True

    def _fact(subject: str, kind: str, value: str) -> None:
        if skip_facts:
            return
        if facts_out is not None:
            facts_out.append((subject, kind, value))
            return
        if emitted is not None:
            key = subject if kind == "src_type" else f"{subject}{_FACT_KEY_PART[kind]}{value}"
            if key in emitted:
                return
            emitted[key] = "prov_fact"
            if kind in _FACT_MULTI:
                suffix, counter = _FACT_MULTI[kind]
                seen = int(emitted.get(subject + suffix, "0")) + 1
                emitted[subject + suffix] = str(seen)
                if seen == 2:
                    _count(counter)
        lines.append(prov_fact_line(subject, kind, value, graph_iri))

    # ── CHO node (rule 1) ─────────────────────────────────────────────────────
    cho_nt = f"<{ddb_cho_uri}>"
    if v.src_uri:
        lines.append(make_nq(cho_nt, f"<{PROV_DERIVED}>", f"<{v.src_uri}>", graph_iri))
    elif v.href_skipped:
        _count("prov_iri_skipped_href")
    if v.set_uri:
        lines.append(make_nq(cho_nt, f"<{DCTERMS_IS_PART_OF}>", f"<{v.set_uri}>", graph_iri))
    if v.ingest_dt:
        lines.append(make_nq(cho_nt, f"<{PROV_GEN_TIME}>",
                             f'"{_escape_literal(v.ingest_dt)}"^^<{XSD_DATETIME}>', graph_iri))
    if v.ref_val and v.ref_val != v.item_id:
        # the DDB item holding the source description; no self-reference (D19 item 3)
        lines.append(make_nq(cho_nt, f"<{DCTERMS_REF}>",
                             f"<{_sanitize_iri(DDB_ITEM_BASE + v.ref_val)}>", graph_iri))
    if not v.set_uri:
        # missing parts stay on the CHO (amendment item 3)
        if v.xslt_uri:
            lines.append(make_nq(cho_nt, f"<{PROV_ATTRIBUTED}>", f"<{v.xslt_uri}>", graph_iri))
        if v.revision:
            lines.append(make_nq(cho_nt, f"<{OWL_VERSION_INFO}>", f'"{_escape_literal(v.revision)}"', graph_iri))

    # ── Graph-level lines (rule 7) ────────────────────────────────────────────
    if _claim(PROV_GRAPH_LEVEL_KEY, "prov_graph"):
        lines.extend(prov_graph_level_lines(graph_iri))

    # ── Dataset node (rule 6) ─────────────────────────────────────────────────
    if v.ds_uri and _claim(v.ds_uri, "prov_dataset"):
        ds_nt = f"<{v.ds_uri}>"
        lines.append(make_nq(ds_nt, f"<{RDF_TYPE}>", f"<{DCAT_DATASET}>", graph_iri))
        lines.append(make_nq(ds_nt, f"<{RDF_TYPE}>", f"<{PROV_ENTITY}>",  graph_iri))
        lines.append(make_nq(ds_nt, f"<{DCTERMS_ID}>", f'"{_escape_literal(v.dataset_id)}"', graph_iri))
        if v.dataset_label:
            lines.append(make_nq(ds_nt, f"<{RDFS_LABEL}>",
                                 f'"{_escape_literal(v.dataset_label)}"@de', graph_iri))
        if v.prov_uri:
            lines.append(make_nq(ds_nt, f"<{PROV_ATTRIBUTED}>", f"<{v.prov_uri}>", graph_iri))
    if v.ds_uri and v.rec_type and is_safe_absolute_iri(v.rec_type):
        _fact(v.ds_uri, "ds_type", v.rec_type)

    # ── XSLT SoftwareAgent node (rule 4) ──────────────────────────────────────
    if v.xslt_uri and _claim(v.xslt_uri, "prov_xslt"):
        lines.extend(xslt_lines(v.xslt_uri, v.label_prefix, v.map_ver, graph_iri))

    # ── edm-set node (rule 3) ─────────────────────────────────────────────────
    if v.set_uri and _claim(v.set_uri, "prov_edm_set"):
        lines.extend(edm_set_lines(v.set_uri, v.xslt_uri, v.revision, v.ds_uri, graph_iri))

    # ── DDB Agent node (fixed URI) ────────────────────────────────────────────
    if _claim(DDB_BASE, "prov_ddb"):
        ddb_nt = f"<{DDB_BASE}>"
        lines.append(make_nq(ddb_nt, f"<{RDF_TYPE}>", f"<{PROV_AGENT}>", graph_iri))
        lines.append(make_nq(ddb_nt, f"<{RDF_TYPE}>", f"<{FOAF_ORG}>",   graph_iri))
        lines.append(make_nq(ddb_nt, f"<{FOAF_NAME}>", '"Deutsche Digitale Bibliothek"', graph_iri))

    # ── Provider Agent node ───────────────────────────────────────────────────
    if v.prov_uri and _claim(v.prov_uri, "prov_provider"):
        prov_nt = f"<{v.prov_uri}>"
        lines.append(make_nq(prov_nt, f"<{RDF_TYPE}>", f"<{PROV_AGENT}>", graph_iri))
        lines.append(make_nq(prov_nt, f"<{RDF_TYPE}>", f"<{FOAF_ORG}>",   graph_iri))
        if v.provider_name:
            lines.append(make_nq(prov_nt, f"<{FOAF_NAME}>", f'"{_escape_literal(v.provider_name)}"', graph_iri))
        if v.provider_uri:
            if is_safe_absolute_iri(v.provider_uri):
                lines.append(make_nq(prov_nt, f"<{SCHEMA_URL}>", f"<{v.provider_uri}>", graph_iri))
            else:
                _count("prov_iri_skipped_provider_uri")
        if v.provider_id:
            lines.append(make_nq(prov_nt, f"<{DCTERMS_ID}>", f'"{_escape_literal(v.provider_id)}"', graph_iri))
        if v.provider_isil:
            # Decision 27 (amended 2026-12-15): wdt:P791 "<code>" + owl:sameAs <ZDB IRI>, one helper for both writers
            pairs = isil_triples(v.provider_isil)
            for pred, obj_nt in pairs:
                lines.append(make_nq(prov_nt, f"<{pred}>", obj_nt, graph_iri))
            if not pairs:
                _count("provider_isil_unparsed")

    # ── Source record (rule 2): shared facts, then the record's own binary lines ──
    if v.src_uri:
        _fact(v.src_uri, "src_type", "")
        if v.ds_uri:
            _fact(v.src_uri, "src_part", v.ds_uri)
        if v.rec_type and is_safe_absolute_iri(v.rec_type):
            _fact(v.src_uri, "src_conforms", v.rec_type)
        lines.extend(_binary_lines(record, f"<{v.src_uri}>", graph_iri, _count))

    return lines


def _binary_lines(record: dict[str, Any], src_nt: str, graph_iri: str, count: Callable[[str], None]) -> NQList:
    """The binary lines of one record on its source record, each distinct line once (draft 39 rule 2)."""
    out: dict[NQuad, None] = {}
    for binary in coerce_list((record.get("binaries") or {}).get("binary")):
        if not isinstance(binary, dict):
            continue
        ref   = (binary.get("ref")            or "").strip()
        name  = (binary.get("name")           or "").strip()
        name2 = (binary.get("name2")          or "").strip()
        kind  = (binary.get("kind")           or "").strip()
        lpath = (binary.get("local_pathname") or "").strip()
        if ref:
            out[make_nq(src_nt, f"<{DC_ID}>", f'"{_escape_literal(ref)}"', graph_iri)] = None
        if name:
            out[make_nq(src_nt, f"<{DC_TITLE}>", f'"{_escape_literal(name)}"@de', graph_iri)] = None
        desc = (name2 + " | " + name) if name2 and name else (name2 or name)
        if desc:
            out[make_nq(src_nt, f"<{DC_DESCRIPTION}>", f'"{_escape_literal(desc)}"@de', graph_iri)] = None
        if kind:
            if is_safe_absolute_iri(kind):
                out[make_nq(src_nt, f"<{DCTERMS_RIGHTS}>", f"<{kind}>", graph_iri)] = None
            else:
                count("prov_iri_skipped_rights")
        if lpath:
            if is_safe_absolute_iri(lpath):
                out[make_nq(src_nt, f"<{DCTERMS_SOURCE}>", f"<{lpath}>", graph_iri)] = None
            else:
                count("prov_iri_skipped_local_pathname")
    return list(out)


def _first_htype(value: object) -> str:
    """First whitespace-separated code of a hierarchyType value (str, {"$": …} or list); '' if none."""
    items = [value] if isinstance(value, str) else coerce_list(value)  # coerce_list drops plain strings
    for item in items:
        text = item if isinstance(item, str) else (item.get("$") or "") if isinstance(item, dict) else ""
        parts = str(text).split()
        if parts:
            return parts[0]
    return ""


def parent_ref_key(ref: str) -> str:
    """Normalise a parent reference as the mocho isPartOf emitter does: bare 32-char id → DDB item IRI."""
    ref = _sanitize_iri(ref.strip())
    if len(ref) == 32 and not ref.startswith("http"):
        return DDB_ITEM_BASE + ref
    return ref


def build_physical_thing_htypes(rdf: dict[str, object]) -> dict[str, str]:
    """Map each PhysicalThing `about` (normalised like a parent reference) → its first hierarchyType code.

    PhysicalThing[] holds the record's ancestor nodes; nodes without an about are skipped.
    """
    index: dict[str, str] = {}
    for thing in coerce_list(rdf.get("PhysicalThing")):
        if not isinstance(thing, dict):
            continue
        htype = _first_htype(thing.get("hierarchyType"))
        for part in str(thing.get("about") or "").split():
            index[parent_ref_key(part)] = htype
    return index


def archival_link_status(
    child_htype: str | None, parent_uri: str, own_uri: str, pt_htypes: dict[str, str],
) -> str:
    """Classify one isPartOf link of a record (tgdk-D11 decision 5).

    "rico"       child and parent are both archival levels → rico:isDirectlyIncludedIn
    "unresolved" archival child, but the parent's level is unknown (not in PhysicalThing[], no htype
                 code there, or the record names itself) → dcterms:isPartOf
    ""           non-archival child, or a parent with a known non-archival htype → dcterms:isPartOf
    Only the record's own PhysicalThing[] is read, one level up, so cycles cannot loop.
    """
    child = (child_htype or "").split()
    if not child or child[0] not in ARCHIVAL_HTYPES:
        return ""
    if parent_uri == own_uri:
        return "unresolved"
    parent_htype = pt_htypes.get(parent_uri, "")
    if parent_htype in ARCHIVAL_HTYPES:
        return "rico"
    if parent_htype.startswith("htype_"):
        return ""
    return "unresolved"




def subject_texts(subject_vals: list[Any], concepts_index: dict[str, dict[str, Any]]) -> list[str]:
    """The subject text of each value (draft 33 rule 3): its $ (or the value itself if a plain string);
    without one, the prefLabels of the record's Concept whose about is the value's resource. NFC-normalised."""
    texts: list[str] = []
    for val in subject_vals:
        if isinstance(val, str):
            if val.strip():
                texts.append(unicodedata.normalize("NFC", val.strip()))
            continue
        if not isinstance(val, dict):
            continue
        literal = (val.get("$") or "").strip() if isinstance(val.get("$"), str) else ""
        if literal:
            texts.append(unicodedata.normalize("NFC", literal))
            continue
        resource = (val.get("resource") or "").strip() if isinstance(val.get("resource"), str) else ""
        concept = concepts_index.get(resource) if resource else None
        if concept is None:
            continue
        for pl in coerce_list(concept.get("prefLabel")):
            label = (pl.get("$") or "") if isinstance(pl, dict) else pl if isinstance(pl, str) else ""
            if isinstance(label, str) and label.strip():
                texts.append(unicodedata.normalize("NFC", label.strip()))
    return texts


def has_speech_term(texts: list[str], terms: tuple[str, ...]) -> bool:
    """True if a text holds a term as a whole word, case-insensitive (draft 33 rule 4).

    Whole word: the characters next to the match are not letters (str.isalpha, so ä, ö, ü, ß are letters).
    Text and terms are NFC-normalised before matching.
    """
    for term in terms:
        pattern = re.compile(re.escape(unicodedata.normalize("NFC", term)), re.IGNORECASE)
        for text in texts:
            norm = unicodedata.normalize("NFC", text)
            for m in pattern.finditer(norm):
                before = norm[m.start() - 1] if m.start() > 0 else ""
                after  = norm[m.end()] if m.end() < len(norm) else ""
                if not before.isalpha() and not after.isalpha():
                    return True
    return False


def retype_entities(
    sector: str,
    mediatype: str,
    htype_code: str | None,
    dctype_vals: list,
    cho_nt: str,
    mediatype_class_map: dict,
    htype_map: dict,
    audio_type2class: dict,
    graph_iri: str,
    *,
    speech_subject: bool = False,
) -> tuple[NQList, str, str, dict]:
    """Dispatch rdf:type triples for a ProvidedCHO (class dispatch by sector, media type and htype).

    Returns (lines, target_class_full_iri, wemi, dispatch_flags).
    target_class is used for property alignment lookup; wemi for contributor column selection.
    speech_subject: a subject text of the record holds a speech term (draft 33, cls-D37); a group-A
    audio record is then typed aco:AudioManifestation instead of mo:MusicalManifestation.
    dispatch_flags: {"htype_used": bool, "fallback": bool, "audio_speech_override": 0 | 1}
    """
    lines: NQList = []
    typed: set[str] = set()

    def _add_type(iri: str) -> None:
        # one rdf:type triple per class: layers 1 and 2 can name the same class (D30)
        if iri not in typed:
            typed.add(iri)
            lines.append(make_nq(cho_nt, f"<{RDF_TYPE}>", f"<{iri}>", graph_iri))
    row = (
        mediatype_class_map.get((sector, mediatype))
        or mediatype_class_map.get(("any", "any"))
        or {}
    )
    use_htype  = row.get("use_htype", False)
    # No media-type row for this record (e.g. no media type at all): the sector's htype rule still
    # decides in sectors 1 and 2 (cls-D52 decision 29); the fallback applies only if it gives nothing.
    if (sector, mediatype) not in mediatype_class_map and sector in HTYPE_SECTORS:
        use_htype = True
    rdf_type_w = row.get("rdf_type_w", "")
    rdf_type_m = row.get("rdf_type_m", "")

    primary_class = ""
    htype_used    = False
    speech_override = 0

    # Layer 1: htype-derived class (for htype-first strata)
    # hierarchyType may be space-separated (e.g. "htype_007 htype_020"); use first for dispatch
    if use_htype and htype_code:
        entry = htype_map.get(htype_code.split()[0])
        if entry:
            type_iris, rst_iris = entry
            for t in type_iris:
                _add_type(t)
            for r in rst_iris:
                lines.append(make_nq(cho_nt, f"<{RICO_HAS_RST}>", f"<{r}>", graph_iri))
            # The first class of the htype row drives property alignment (DoCO retired, cls-D05).
            primary_class = type_iris[0]
            htype_used    = True

    # Archival levels typed by layer 1 keep only their RiC-O classes: no media-type class
    # (cls-D22 decision 1); the media type stays in mocho:mediaType. Records the htype layer
    # does not type (use_htype False, e.g. sector 4 mt002) are left as they are.
    if htype_used and htype_code and htype_code.split()[0] in ARCHIVAL_HTYPES:
        rdf_type_w = rdf_type_m = ""

    # Layer 2: fixed mediatype class (always emit if set; added on top of layer 1)
    # For mt001 dc:type-first strata, rdf_type_m is deferred to audio group dispatch (Layer 3)
    # so that Group A emits mo:MusicalManifestation instead of aco:AudioManifestation (B1).
    _aco_audio     = "https://w3id.org/ac-ontology/aco#AudioManifestation"
    _mo_mani       = "http://purl.org/ontology/mo/MusicalManifestation"
    _audio_dispatch = rdf_type_m == _aco_audio and bool(dctype_vals) and not use_htype
    if rdf_type_w:
        _add_type(rdf_type_w)
        if not primary_class:
            primary_class = rdf_type_w
    if rdf_type_m and not _audio_dispatch:
        _add_type(rdf_type_m)
        if not primary_class:
            primary_class = rdf_type_m

    # Audio group dispatch: Group A dc:type → mo:MusicalManifestation on the ProvidedCHO (D16).
    # The ProvidedCHO stays at Manifestation level; mo:MusicalWork is reserved for a
    # separate Work node and never typed on the CHO. werk_staging follows werk_groups.py (D30), not this class.
    if _audio_dispatch:
        _matched = False
        for dct in dctype_vals:
            dc_text = (dct.get("$") or "").strip() if isinstance(dct, dict) else ""
            group = audio_type2class.get((sector, dc_text)) or audio_type2class.get(("", dc_text))
            if group == "A":
                # a speech subject overrides the musical class (draft 33, cls-D37; speech wins, G2)
                if speech_subject:
                    _add_type(_aco_audio)
                    primary_class = _aco_audio
                    speech_override = 1
                else:
                    _add_type(_mo_mani)
                    primary_class = _mo_mani
                _matched = True
                break
        if not _matched:
            _add_type(_aco_audio)
            if not primary_class:
                primary_class = _aco_audio

    # D9 fallback — no class resolved
    is_fallback = not primary_class
    if is_fallback:
        fallback = MOCHO_NS + "Manifestation"
        _add_type(fallback)
        primary_class = fallback

    # hierarchyType may be space-separated; emit one triple per code with correct URI form
    # (raw: "htype_007" → vocnet: "ht007")
    if htype_code:
        for _code in htype_code.split():
            _uri_code = _code.replace("htype_", "ht")
            lines.append(make_nq(cho_nt, f"<{MOCHO_HIERARCHY_TYPE}>",
                                 f"<{_HTYPE_PREFIX}{_uri_code}>", graph_iri))

    wemi = _CLASS_WEMI.get(primary_class, "M")
    return lines, primary_class, wemi, {"htype_used": htype_used, "fallback": is_fallback,
                                        "audio_speech_override": speech_override}


def emit_subject_triples(
    cho_nt: str,
    subject_vals: list,
    concepts_index: dict[str, dict],
    graph_iri: str,
    index: MochoIndex | None = None,
    ctr: Counter[str] | None = None,
) -> NQList:
    """Emit dcterms:subject (IRI path) or dc:subject (literal path) per value (D1 amended)."""
    lines: NQList = []
    seen: set[str] = set()
    _index = index or MochoIndex()
    _ctr: Counter[str] = ctr if ctr is not None else Counter()
    for val in subject_vals:
        if not isinstance(val, dict):
            continue
        resource_raw = (val.get("resource") or "").strip()
        label        = (val.get("$")        or "").strip()
        lang         = (val.get("lang")     or "").strip()
        if resource_raw:
            for uri in mocho_resource_uris(resource_raw, _index, "Concept", _ctr):
                if uri in seen:
                    continue
                seen.add(uri)
                lines.append(make_nq(cho_nt, f"<{DCTERMS_SUBJECT}>", f"<{uri}>", graph_iri))
                concept = concepts_index.get(resource_raw) or concepts_index.get(uri)
                if concept:
                    for pl in coerce_list(concept.get("prefLabel")):
                        for obj_nt in value_to_nt_obj(pl):
                            lines.append(make_nq(f"<{uri}>", f"<{RDFS_LABEL}>",
                                                 obj_nt, graph_iri))
        elif label:
            key = f"lit:{label}"
            if key in seen:
                continue
            seen.add(key)
            escaped = _escape_literal(label)
            obj_nt  = f'"{escaped}"@{lang}' if lang else f'"{escaped}"'
            lines.append(make_nq(cho_nt, f"<{DC_SUBJECT}>", obj_nt, graph_iri))
    return lines


def emit_hastype_triples(
    cho_nt: str,
    hastype_vals: list,
    concepts_index: dict[str, dict],
    graph_iri: str,
    index: MochoIndex | None = None,
    ctr: Counter[str] | None = None,
) -> NQList:
    """Emit edm:hasType + rdfs:label stub for each IRI-valued hasType entry.

    Bare IDs take their graph/mocho IRI from the record's MochoIndex (dangling: concept/<id>, draft 18).
    Literal-only values (no resource) are silently skipped — edm:hasType range is skos:Concept.
    """
    lines: NQList = []
    seen: set[str] = set()
    _index = index or MochoIndex()
    _ctr: Counter[str] = ctr if ctr is not None else Counter()
    for val in coerce_list(hastype_vals):
        if not isinstance(val, dict):
            continue
        resource_raw = (val.get("resource") or "").strip()
        if not resource_raw:
            continue
        for uri in mocho_resource_uris(resource_raw, _index, "Concept", _ctr):
            if uri in seen:
                continue
            seen.add(uri)
            lines.append(make_nq(cho_nt, f"<{EDM_HAS_TYPE}>", f"<{uri}>", graph_iri))
            concept = concepts_index.get(resource_raw) or concepts_index.get(uri)
            if concept:
                for pl in coerce_list(concept.get("prefLabel")):
                    for obj_nt in value_to_nt_obj(pl):
                        lines.append(make_nq(f"<{uri}>", f"<{RDFS_LABEL}>",
                                             obj_nt, graph_iri))
    return lines


def emit_current_location_triples(
    cho_nt: str,
    currentloc_vals: object,
    places_index: dict[str, dict],
    graph_iri: str,
    index: MochoIndex | None = None,
    ctr: Counter[str] | None = None,
) -> NQList:
    """Emit edm:currentLocation triples with optional rdfs:label stub from matching edm:Place.

    URI values: emit <cho> edm:currentLocation <uri> + <uri> rdfs:label <prefLabel> if found.
    Multi-URI resource fields are split; bare IDs are expanded. Deduplicates URIs per record.
    A bare-ID part that names no node of the record ("#/currentLocation/") gives nothing and is counted
    current_location_dangling, not unindexed (draft 29). A text-only value, or one whose parts are all
    dangling, writes its text on the datatype variant of rdai:P40162 "has location of item"
    (cls-D73), counted current_location_text.
    No rdf:type emitted for Place stubs in mocho graph (D17).
    """
    edm_current_location = EDM_NS + "currentLocation"
    lines: NQList = []
    seen: set[str] = set()
    _index = index or MochoIndex()
    _ctr: Counter[str] = ctr if ctr is not None else Counter()

    for val in coerce_list(currentloc_vals):
        if not isinstance(val, dict):
            continue
        resource_raw = (val.get("resource") or "").strip()
        label        = (val.get("$")        or "").strip()
        lang         = (val.get("lang")     or "").strip()

        kept = ""
        if resource_raw:
            parts = resource_raw.split()
            known = set(_index.terms) | _index.no_iri
            dangling = [p for p in parts if is_dangling_id(p, known)]
            _ctr["current_location_dangling"] += len(dangling)
            kept = " ".join(p for p in parts if p not in dangling)
        if kept:
            for uri in mocho_resource_uris(kept, _index, "Place", _ctr):
                if uri in seen:
                    continue
                seen.add(uri)
                lines.append(make_nq(cho_nt, f"<{edm_current_location}>",
                                     f"<{uri}>", graph_iri))
                place = places_index.get(resource_raw) or places_index.get(uri)
                if place:
                    for pl in coerce_list(place.get("prefLabel")):
                        for obj_nt in value_to_nt_obj(pl):
                            lines.append(make_nq(f"<{uri}>", f"<{RDFS_LABEL}>",
                                                 obj_nt, graph_iri))
        elif label:
            escaped = _escape_literal(label)
            obj_nt  = f'"{escaped}"@{lang}' if lang else f'"{escaped}"'
            lines.append(make_nq(cho_nt, f"<{RDAI_P40162_DATATYPE}>", obj_nt, graph_iri))
            _ctr["current_location_text"] += 1
    return lines


def _bare_name_nt(label: str, lang: str) -> str:
    """The name with brackets dropped as a literal: an agent node's label when no prefLabel is known (draft 15)."""
    bare = link_key(label)
    if not bare:
        return ""
    escaped = _escape_literal(bare)
    return f'"{escaped}"@{lang}' if lang else f'"{escaped}"'


def _role_lines(cho_nt: str, uri: str, preds: list[tuple[str, str]], roles: RoleCtx, graph_iri: str) -> NQList:
    """Role lines of one IRI, each (predicate, canonical_gnd(IRI)) once per record (draft 15 §C)."""
    out: NQList = []
    for pred, _ in preds:
        key = (pred, canonical_gnd(uri))
        if key not in roles.lines:
            roles.lines.add(key)
            out.append(make_nq(cho_nt, f"<{pred}>", f"<{uri}>", graph_iri))
    return out


def _role_literals(cho_nt: str, pred: str, role: dict, graph_iri: str) -> NQList:
    """dc:creator / dc:contributor literals of a linked value and of the values merged into it (G1 (b))."""
    out: NQList = []
    for result in [role, *role.get("merged", [])]:
        for name, lang in result.get("literals", []):
            escaped = _escape_literal(name)
            line = make_nq(cho_nt, f"<{pred}>", f'"{escaped}"@{lang}' if lang else f'"{escaped}"', graph_iri)
            if line not in out:
                out.append(line)
    return out


def emit_creator_triples(
    cho_nt: str,
    creator_vals: list,
    agents_index: dict[str, AgentDict],
    target_class: str,
    class_prop_align: PropAlign,
    graph_iri: str,
    index: MochoIndex | None = None,
    ctr: Counter[str] | None = None,
    roles: RoleCtx | None = None,
    variant_ctr: Counter[str] | None = None,
) -> NQList:
    """Emit class-specific creator predicate (Track 1) and dcterms:creator agent stub (Track 2).

    Both tracks run independently for each creator value (D2). Draft 15: a value with role
    rows (ROLE_KEY) gets one role line per predicate on each of its role IRIs (GND with ID, DDB organisation,
    or resolved by draft 14/34); the role replaces a class-specific Track 1 property, never dcterms: or rico:
    (cls-D68 decision 1), and the delivered string stays as dc:creator when a part gives no role (G1 (b)).
    An agent node's label is the Agent's prefLabel, else the name with brackets dropped, never the delivered
    string (draft 15 §C).
    """
    lines: NQList = []
    dc_creator_iri = "http://purl.org/dc/elements/1.1/creator"
    # Track 1 writes IRI objects only (a name goes to dc:creator), so its property is the object variant (draft 28)
    track1_prop    = rda_object_variant(class_prop_align.get((target_class, dc_creator_iri), ""))
    track1_variant = track1_prop != class_prop_align.get((target_class, dc_creator_iri), "")
    # cls-D63: on mocho:hasCreator the creator IRI is an agent node of its own (typed and labelled)
    stub_on_track1 = track1_prop == MOCHO_NS + "hasCreator"
    typed: set[str] = set()   # agent IRIs whose rdf:type / rdfs:label lines are written, so each is written once

    def _agent_stub(agent_nt: str, labels: list[str]) -> None:
        if agent_nt in typed:
            return
        typed.add(agent_nt)
        lines.append(make_nq(agent_nt, f"<{RDF_TYPE}>", f"<{MOCHO_AGENT}>", graph_iri))
        for obj_nt in labels:
            lines.append(make_nq(agent_nt, f"<{RDFS_LABEL}>", obj_nt, graph_iri))

    for val in coerce_list(creator_vals):
        if not isinstance(val, dict):
            continue
        resource_raw = (val.get("resource") or "").strip()
        label        = (val.get("$")        or "").strip()
        lang         = (val.get("lang")     or "").strip()
        primary_resource = resource_raw.split()[0] if resource_raw else ""

        name_nt = ""
        if label:
            escaped = _escape_literal(label)
            name_nt = f'"{escaped}"@{lang}' if lang else f'"{escaped}"'
        bare_nt = _bare_name_nt(label, lang)
        role = val.get(ROLE_KEY)
        preds = role_preds(role, roles.wemi) if roles is not None else []
        resolved = bool(val.get(RESOLVED_KEY))
        uris: list[str] = []
        if resource_raw and (track1_prop or role is not None):
            # without a Track 1 property the IRIs serve only the role lines: not counted in mocho_iri
            uris = mocho_resource_uris(resource_raw, index or MochoIndex(), "Agent",
                                       (ctr if ctr is not None else Counter()) if track1_prop else Counter())
        role_uris = [u for u in uris if resolved or is_link_target(u)] if role is not None else []
        replace = bool(preds and track1_prop and p0_is_replaced(track1_prop))
        agent = resolve_agent(primary_resource, agents_index) if resource_raw else None
        pref = [o for pl in coerce_list(agent.get("prefLabel")) for o in value_to_nt_obj(pl)] if agent else []

        # Track 1: class-specific predicate for an IRI. A name alone goes to dc:creator, the data property,
        # whatever the row's object property is (cls-D56 decision 2, cls-D63).
        track1_lines: set[str] = set()
        if track1_prop:
            if resource_raw:
                for uri in uris:
                    if replace and uri in role_uris:
                        continue   # the role predicate takes the place of the class property (cls-D68 decision 1)
                    track1_lines.add(make_nq(cho_nt, f"<{track1_prop}>", f"<{uri}>", graph_iri))
                    lines.append(make_nq(cho_nt, f"<{track1_prop}>", f"<{uri}>", graph_iri))
                    if track1_variant and variant_ctr is not None:
                        variant_ctr["rda_object_variant"] += 1
                    # a value resolved by draft 14 gets its agent node on every row (spec 14 §C)
                    if stub_on_track1 or resolved:
                        _agent_stub(f"<{uri}>", pref or ([bare_nt] if bare_nt else []))
            elif label:
                lines.append(make_nq(cho_nt, f"<{dc_creator_iri}>", name_nt, graph_iri))

        if role is not None and roles is not None:
            for uri in role_uris:
                lines.extend(_role_lines(cho_nt, uri, preds, roles, graph_iri))
                if preds:
                    _agent_stub(f"<{uri}>", pref or ([bare_nt] if bare_nt else []))
            if role_uris and preds:
                roles.count_pairs(preds, replace and track1_prop not in {p for p, _ in preds})
            literal_lines = _role_literals(cho_nt, dc_creator_iri, role, graph_iri) if role_uris else []
            lines.extend(literal_lines)
            roles.count_value(role, bool(role_uris), bool(literal_lines))

        # Track 2: generic dcterms:creator + agent stub (D2 — both tracks always run)
        if agent:
            agent_uri = _sanitize_iri(str(agent.get("about") or "").strip())
            if agent_uri and is_ddb_or_gnd(agent_uri):
                track2 = make_nq(cho_nt, f"<{DCTERMS_CREATOR}>", f"<{agent_uri}>", graph_iri)
                # a resolved value on a dcterms:creator row: Track 1 already wrote this line (spec 14 §C)
                if not (val.get(RESOLVED_KEY) and track2 in track1_lines):
                    lines.append(track2)
                pref = [o for pl in coerce_list(agent.get("prefLabel")) for o in value_to_nt_obj(pl)]
                _agent_stub(f"<{agent_uri}>", pref or ([bare_nt] if bare_nt else []))
    return lines


def iri_predicate(pred: str, counter: Counter[str] | None = None) -> str:
    """The predicate for an IRI object: a DC agent element becomes its DCT counterpart (cls-D56 amendment).

    Any other predicate comes back unchanged. counter, if given, counts each reroute by the original IRI.
    """
    target = DC_AGENT_IRI_TARGET.get(pred)
    if target is None:
        return pred
    if counter is not None:
        counter[pred] += 1
    return target


def rda_object_variant(pred: str, counter: Counter[str] | None = None) -> str:
    """The object variant of a canonical RDA element property (…/Elements/<set>/object/P<n>), for an IRI object
    (sprint-01 draft 28, cls-D30); any other predicate comes back unchanged. counter, if given, gets
    "rda_object_variant" per call that changes the predicate; callers pass it where a line is written."""
    match = RDA_ELEMENT_RE.match(pred)
    if match is None:
        return pred
    if counter is not None:
        counter["rda_object_variant"] += 1
    return f"http://rdaregistry.info/Elements/{match.group(1)}/object/{match.group(2)}"


def canonical_gnd_term(term: str) -> str:
    """An N-Triples IRI term with a GND IRI in its https form (canonical_gnd); any other term unchanged."""
    if term.startswith("<") and term.endswith(">"):
        return f"<{canonical_gnd(term[1:-1])}>"
    return term


def contributor_event_props(types: list[str], lido_dispatch: dict[str, dict], prop_col: str) -> list[str]:
    """Properties of a contributor whose IRI takes part in events of these LIDO types (draft 35 rule 2).

    Every distinct specific property, sorted; when every type is fallback (no row, or dc:contributor), only
    dc:contributor, which iri_predicate then moves to dcterms:contributor.
    """
    specific: set[str] = set()
    for lido_type in types:
        row = lido_dispatch.get(lido_type)
        cell = (row.get(prop_col) or row.get("dc_agent_fallback") or DC_CONTRIBUTOR) if row else DC_CONTRIBUTOR
        if cell != DC_CONTRIBUTOR:
            specific.add(cell)
    return sorted(specific) or [DC_CONTRIBUTOR]


def emit_contributor_triples(
    cho_nt: str,
    contributor_vals: list,
    event_participant_index: dict[str, set[str]],
    lido_dispatch: dict[str, dict],
    target_class: str,
    wemi: str,
    graph_iri: str,
    index: MochoIndex | None = None,
    agents_index: dict[str, AgentDict] | None = None,
    rerouted: Counter[str] | None = None,
    ctr: Counter[str] | None = None,
    event_ctr: Counter[str] | None = None,
    roles: RoleCtx | None = None,
    variant_ctr: Counter[str] | None = None,
) -> NQList:
    """Emit contributor triples using LIDO event-type dispatch (D3/D25).

    A participant of events of several types (draft 35, Decision 3 second amendment) gets every specific
    property of the record's column; a fallback type (no lido_event_types row, or a dc:contributor cell) only
    counts when no type is specific. Each (property, IRI) and each agent-node line is written once per record.
    An agent IRI never stays on dc:contributor: iri_predicate moves it to dcterms:contributor.
    event_ctr counts CONTRIBUTOR_EVENT_KEYS per value with an IRI.

    Draft 15: on a role IRI (GND with ID, DDB organisation, or resolved) a value with role rows gets its role
    lines, which replace the class-specific event properties but not dcterms: / rico: ones (cls-D68 decision 1);
    the dc:contributor literal stays when a part gives no role (G1 (b)). Agent labels fall back to the name with
    brackets dropped, never the delivered string (draft 15 §C).
    """
    lines: NQList = []
    prop_col = _CONTRIBUTOR_COL.get((wemi, target_class), "dc_agent_fallback")
    _agents  = agents_index or {}
    _ectr: Counter[str] = event_ctr if event_ctr is not None else Counter()
    written: set[tuple[str, str, str]] = set()   # (subject, predicate, object) with GND IRIs as canonical_gnd

    def _write(s_nt: str, p_nt: str, o_nt: str) -> bool:
        key = (canonical_gnd_term(s_nt), p_nt, canonical_gnd_term(o_nt))
        if key in written:
            return False
        written.add(key)
        lines.append(make_nq(s_nt, p_nt, o_nt, graph_iri))
        return True

    for val in coerce_list(contributor_vals):
        if not isinstance(val, dict):
            continue
        resource_raw     = (val.get("resource") or "").strip()
        label            = (val.get("$")        or "").strip()
        lang             = (val.get("lang")     or "").strip()
        primary_resource = resource_raw.split()[0] if resource_raw else ""

        if resource_raw:
            types = sorted(event_participant_index.get(primary_resource, set()))
            props = contributor_event_props(types, lido_dispatch, prop_col)
            resolved = val.get(RESOLVED_KEY)
            # draft 34 name match and its rule C (amendment 3) count as matched
            source = ("delivered" if not resolved
                      else "matched" if resolved.get("via") in ("label", "record") else "resolved")
            kind = "none" if not types else ("types_1" if len(types) == 1 else "types_2plus")
            _ectr[f"contributor_event_{kind}_{source}"] += 1
            if len(props) > 1:
                _ectr[f"contributor_event_props_2plus_{source}"] += 1
            agent     = resolve_agent(primary_resource, _agents)
            pref_list = coerce_list(agent.get("prefLabel")) if agent else []
            bare_nt   = _bare_name_nt(label, lang)
            role      = val.get(ROLE_KEY)
            preds     = role_preds(role, roles.wemi) if roles is not None else []
            role_preds_set = {p for p, _ in preds}
            uris = mocho_resource_uris(resource_raw, index or MochoIndex(), "Agent",
                                       ctr if ctr is not None else Counter())
            role_uris = [u for u in uris if resolved or is_link_target(u)] if role is not None else []
            conflict = False
            for uri in uris:
                agent_nt = f"<{uri}>"
                with_role = bool(preds) and uri in role_uris
                for prop in props:
                    dct_pred = iri_predicate(prop)
                    pred = rda_object_variant(dct_pred)   # draft 28: role predicates are object variants too
                    if with_role and p0_is_replaced(pred):
                        conflict = conflict or pred not in role_preds_set
                        continue   # the role predicate takes the place of the class property (cls-D68 decision 1)
                    if _write(cho_nt, f"<{pred}>", agent_nt):
                        if dct_pred != prop and rerouted is not None:
                            rerouted[prop] += 1   # counted per written line, as iri_predicate does
                        if pred != dct_pred and variant_ctr is not None:
                            variant_ctr["rda_object_variant"] += 1
                if with_role and roles is not None:
                    lines.extend(_role_lines(cho_nt, uri, preds, roles, graph_iri))
                _write(agent_nt, f"<{RDF_TYPE}>", f"<{MOCHO_AGENT}>")
                if pref_list:
                    for pl in pref_list:
                        for obj_nt in value_to_nt_obj(pl):
                            _write(agent_nt, f"<{RDFS_LABEL}>", obj_nt)
                elif bare_nt:
                    _write(agent_nt, f"<{RDFS_LABEL}>", bare_nt)
            if role is not None and roles is not None:
                if role_uris and preds:
                    roles.count_pairs(preds, conflict)
                literal_lines = _role_literals(cho_nt, DC_CONTRIBUTOR, role, graph_iri) if role_uris else []
                lines.extend(literal_lines)
                roles.count_value(role, bool(role_uris), bool(literal_lines))
        elif label:
            # a name without a resource stays a literal; name matching happens before emission (draft 34)
            escaped = _escape_literal(label)
            obj_nt  = f'"{escaped}"@{lang}' if lang else f'"{escaped}"'
            lines.append(make_nq(cho_nt, f"<{DC_CONTRIBUTOR}>", obj_nt, graph_iri))
            if roles is not None and val.get(ROLE_KEY) is not None:
                roles.count_value(val[ROLE_KEY], False, False)   # no IRI: the delivered literal above
    return lines


def emit_aggregation_triples(agg: dict, cho_nt: str, graph_iri: str, ctr: Counter[str] | None = None) -> NQList:
    """Emit mocho triples derived from the Aggregation block (D23).

    A bare-ID target of isShownAt or object (an internal WebResource ID, no URL) is dropped and counted
    (dropped_source, dropped_thumbnail; Decision 31 point 2); http(s) and urn: targets are written.
    """
    lines: NQList = []
    _ctr: Counter[str] = ctr if ctr is not None else Counter()
    _edm_dp     = EDM_NS + "dataProvider"
    _org_prefix = "http://www.deutsche-digitale-bibliothek.de/organization/"

    is_shown = agg.get("isShownAt") or {}
    if isinstance(is_shown, dict):
        for uri in (is_shown.get("resource") or "").strip().split():
            if is_bare_id(uri):
                _ctr["dropped_source"] += 1
                continue
            lines.append(make_nq(cho_nt, f"<{DCTERMS_SOURCE}>",
                                 f"<{_sanitize_iri(uri)}>", graph_iri))

    for dp in coerce_list(agg.get("dataProvider")):
        if not isinstance(dp, dict):
            continue
        for uri in (dp.get("resource") or "").strip().split():
            if uri.startswith(_org_prefix):
                lines.append(make_nq(cho_nt, f"<{_edm_dp}>",
                                     f"<{_sanitize_iri(uri)}>", graph_iri))

    for obj in coerce_list(agg.get("object")):
        if not isinstance(obj, dict):
            continue
        for uri in (obj.get("resource") or "").strip().split():
            if is_bare_id(uri):
                _ctr["dropped_thumbnail"] += 1
                continue
            lines.append(make_nq(cho_nt, f"<{FOAF_THUMBNAIL}>",
                                 f"<{_sanitize_iri(uri)}>", graph_iri))

    return lines


_OBJ_ID_RE = re.compile(r"[A-Z0-9]{32}")


def _event_types(event: dict) -> set[str]:
    """All hasType resources of an event (a single value or a list)."""
    return {(t.get("resource") or "").strip() for t in coerce_list(event.get("hasType")) if isinstance(t, dict)}


def _view_field_groups(view: object) -> list:
    """The field groups of a record's view block (view.item.fields, any usage), or [] for any other shape."""
    if not isinstance(view, dict):
        return []
    item = view.get("item")
    if not isinstance(item, dict):
        return []
    return [group for group in coerce_list(item.get("fields")) if isinstance(group, dict)]


def view_field_values(view: object, field_id: str) -> list[str]:
    """The contents of every value of every field field_id in the view block (any usage), in group, field, value
    order, repeats kept, stripped of leading and trailing whitespace; a content that is not a non-blank str is
    skipped (draft 45 rule 2)."""
    values: list[str] = []
    for group in _view_field_groups(view):
        for fld in coerce_list(group.get("field")):
            if not isinstance(fld, dict) or fld.get("id") != field_id:
                continue
            for entry in coerce_list(fld.get("value")):
                content = entry.get("content") if isinstance(entry, dict) else None
                if isinstance(content, str) and content.strip():
                    values.append(content.strip())
    return values


def _delivered_event_types(event: dict[str, Any]) -> list[str]:
    """The hasType resources of an event as rule 1 reads them: a dict's resource or a str entry (a bare str
    hasType included), stripped, https read as http, empty ones skipped."""
    types: list[str] = []
    has_type = event.get("hasType")
    for entry in ([has_type] if isinstance(has_type, str) else coerce_list(has_type)):
        raw = entry.get("resource") if isinstance(entry, dict) else entry
        if not isinstance(raw, str):
            continue
        uri = raw.strip()
        if uri.startswith("https://"):
            uri = "http://" + uri[len("https://"):]
        if uri:
            types.append(uri)
    return types


def rdf_with_view_event_types(
    rdf: dict[str, Any], view: object, lookup: dict[str, str], ctr: Counter[str],
) -> dict[str, Any]:
    """The RDF block graph/mocho reads (sprint-01 draft 45; tgdk-D24 option A and its amendment, under tgdk-D23).

    In a record whose events are all "Unknown event" (LIDO_UNKNOWN_EVENT_TYPES), the "Ereignis" values
    (VIEW_FIELD_EREIGNIS) pair with the events by position when there are as many values as events; an event whose
    value equals a lookup label gets that LIDO type. The result is a shallow copy of rdf in which each such event is
    a shallow copy with hasType replaced; with no derived type it is rdf itself. rdf is never changed.

    ctr gets the EVENT_TYPE_VIEW_KEYS and "by_type/<notation>" per derived event.
    """
    events = coerce_list(rdf.get("Event"))
    if not events or not all(isinstance(ev, dict) for ev in events):
        return rdf
    for event in events:
        types = _delivered_event_types(event)
        if not types or not all(t in LIDO_UNKNOWN_EVENT_TYPES for t in types):
            return rdf
    ctr["records_all_unknown"] += 1

    values = view_field_values(view, VIEW_FIELD_EREIGNIS)
    if len(values) != len(events):
        ctr["pairing_skipped_more" if len(values) > len(events) else "pairing_skipped_fewer"] += 1
        if not values:
            ctr["pairing_skipped_none"] += 1
        return rdf
    ctr["records_paired"] += 1
    if len(events) >= 2 and len(set(values)) >= 2:
        ctr["order_risk_records"] += 1

    derived_events: list[Any] = []
    changed = False
    for event, value in zip(events, values):
        uri = lookup.get(value)
        if uri is None:
            ctr["events_no_exact_match"] += 1
            derived_events.append(event)
            continue
        ctr["events_from_view"] += 1
        ctr[f"by_type/{uri.rsplit('/', 1)[-1]}"] += 1
        derived_events.append({**event, "hasType": {"resource": uri, "lang": None, "$": ""}})
        changed = True
    if not changed:
        return rdf
    return {**rdf, "Event": derived_events}


def emit_view_field_triples(view: object, cho_nt: str, graph_iri: str, ctr: Counter[str]) -> NQList:
    """Portal view fields on the object in graph/mocho (sprint-01 draft 51; cls-D69, cls-D71).

    Each value[].content of a field whose id is in VIEW_FIELD_PROPS ("Ausgabe", "Erschienen in"), from every
    usage group, is written as a plain literal exactly as delivered (escaped by _escape_literal), once per
    distinct literal per record and field. A content that is not a non-blank str is skipped.

    ctr gets "<stats key>/records" (records with a line), "<stats key>/values" (lines) and
    "<stats key>/empty_skipped" for each stats key of VIEW_FIELD_PROPS.
    """
    lines: NQList = []
    written: dict[str, set[str]] = {}
    for group in _view_field_groups(view):
        for fld in coerce_list(group.get("field")):
            if not isinstance(fld, dict) or fld.get("id") not in VIEW_FIELD_PROPS:
                continue
            stat, pred_iri = VIEW_FIELD_PROPS[fld["id"]]
            for entry in coerce_list(fld.get("value")):
                content = entry.get("content") if isinstance(entry, dict) else None
                if not isinstance(content, str) or not content.strip():
                    ctr[f"{stat}/empty_skipped"] += 1
                    continue
                obj_nt = f'"{_escape_literal(content)}"'
                seen = written.setdefault(stat, set())
                if obj_nt in seen:
                    continue
                seen.add(obj_nt)
                lines.append(make_nq(cho_nt, f"<{pred_iri}>", obj_nt, graph_iri))
    for stat, objs in written.items():
        ctr[f"{stat}/records"] += 1
        ctr[f"{stat}/values"] += len(objs)
    return lines


def emit_object_timespans(
    rdf: dict, cho_uri: str, sector: str, graph_iri: str, ctr: Counter[str],
    bare_id_to_uri: dict[str, str] | None = None,
) -> NQList:
    """Object → time span in one hop for graph/mocho (sprint-01 drafts 25 and 50).

    For each TimeSpan of the record that a production, creation or publication event links to (cls-D15 third
    amendment) and that has a bound, one blank node _:ts_<obj_id>_<k> (k = position in the record's TimeSpan
    list; cls-D64 decision 1) with <object> mocho:hasTimeSpan, rdf:type edm:TimeSpan and edm:begin / edm:end
    copied as graph/ddbedm writes them (cls-D64 second amendment). Photography events stand in only when no
    origin event gives a node (cls-D15 fifth amendment). Links are matched as the passthrough writes them; a
    record-local link with no TimeSpan node is dangling and gives nothing (cls-D15 fourth amendment).

    ctr gets link_dangling (any event type, unit: distinct event and target per record), link_dangling_origin,
    nodes_written, nodes_photography, node_empty, obj_id_invalid, and per sector
    "by_sector/<sector>/link_dangling" and "by_sector/<sector>/link_dangling_origin".
    """
    obj_id = cho_uri[len(GEMEA_BASE):] if cho_uri.startswith(GEMEA_BASE) else ""
    if not _OBJ_ID_RE.fullmatch(obj_id):
        ctr["obj_id_invalid"] += 1
        return []
    index = bare_id_to_uri if bare_id_to_uri is not None else build_bare_id_index(rdf)

    # TimeSpan subjects as the passthrough mints them; the first entry wins for a repeated subject
    spans: dict[str, tuple[int, dict]] = {}
    for k, ts in enumerate(coerce_list(rdf.get("TimeSpan"))):
        if not isinstance(ts, dict):
            continue
        parts = split_uri_value(ts.get("about") or "")
        if parts:
            spans.setdefault(mint_bare_id("TimeSpan", _sanitize_iri(parts[0])), (k, ts))

    origin: list[str] = []
    photo: list[str] = []
    for n, event in enumerate(coerce_list(rdf.get("Event"))):
        if not isinstance(event, dict):
            continue
        types = _event_types(event)
        is_origin = bool(types & LIDO_ORIGIN_EVENT_TYPES)
        targets: list[str] = []
        for key in ("occuredAt", "occurredAt"):
            for obj_nt in value_to_nt_obj(event.get(key)):
                obj_nt = expand_obj_nt(obj_nt, index)
                if obj_nt.startswith("<") and obj_nt.endswith(">") and obj_nt[1:-1] not in targets:
                    targets.append(obj_nt[1:-1])
        for iri in targets:
            if iri in spans:
                if is_origin:
                    origin.append(iri)
                elif LIDO_PHOTOGRAPHY in types:
                    photo.append(iri)
            elif not iri.startswith(("http://", "https://")):
                ctr["link_dangling"] += 1
                ctr[f"by_sector/{sector}/link_dangling"] += 1
                if is_origin:
                    ctr["link_dangling_origin"] += 1
                    ctr[f"by_sector/{sector}/link_dangling_origin"] += 1

    def nodes(iris: list[str]) -> NQList:
        out: NQList = []
        for iri in dict.fromkeys(iris):  # first use order, no repeats
            k, ts = spans[iri]
            begin = [expand_obj_nt(o, index) for o in value_to_nt_obj(ts.get("begin"))]
            end = [expand_obj_nt(o, index) for o in value_to_nt_obj(ts.get("end"))]
            if not begin and not end:
                ctr["node_empty"] += 1
                continue
            node = f"_:ts_{obj_id}_{k}"
            out.append(make_nq(f"<{cho_uri}>", f"<{MOCHO_HAS_TIMESPAN}>", node, graph_iri))
            out.append(make_nq(node, f"<{RDF_TYPE}>", f"<{EDM_TIMESPAN}>", graph_iri))
            out.extend(make_nq(node, f"<{EDM_BEGIN}>", o, graph_iri) for o in begin)
            out.extend(make_nq(node, f"<{EDM_END}>", o, graph_iri) for o in end)
            ctr["nodes_written"] += 1
        return out

    lines = nodes(origin)
    if not lines and photo:
        lines = nodes(photo)
        ctr["nodes_photography"] += sum(1 for line in lines if f" <{MOCHO_HAS_TIMESPAN}> " in line)
    return lines


def emit_place_stubs(places: object, graph_iri: str, index: MochoIndex | None = None) -> NQList:
    """Emit rdfs:label stubs for each Place entity referenced by the record (D24).

    A bare about takes its graph/mocho IRI place/<id> (draft 18); an http about stays as it is.
    """
    lines: NQList = []
    _index = index or MochoIndex()
    for place in coerce_list(places):
        if not isinstance(place, dict):
            continue
        raw_about = (place.get("about") or "").strip()
        if not raw_about:
            continue
        first = raw_about.split()[0]
        place_uri = _index.terms.get(first) or mint_mocho_node("Place", _sanitize_iri(first)) or first
        place_nt  = f"<{place_uri}>"
        for lbl in coerce_list(place.get("prefLabel")):
            for obj_nt in value_to_nt_obj(lbl):
                lines.append(make_nq(place_nt, f"<{RDFS_LABEL}>", obj_nt, graph_iri))
    return lines


_SECTOR_CODE_RE = re.compile(r"sparte0*(\d+)$")


def _literal_texts(values: object) -> list[str]:
    """Every text of a CHO key, in delivery order: a string as is, else a dict's string $; stripped at the edges.

    Empty texts, dicts without a string $ and other types are dropped; no parsing, no dedupe; lang is not kept
    (werk_staging dc_date and dc_issued).
    """
    texts: list[str] = []
    for v in ([values] if isinstance(values, str) else coerce_list(values)):   # coerce_list drops a bare string
        text = v if isinstance(v, str) else v.get("$") if isinstance(v, dict) else None
        if isinstance(text, str) and text.strip():
            texts.append(text.strip())
    return texts


def werk_staging_row(
    cho_uri: str, cho: dict, target_class: str, sector: str = "", concepts: object = None,
) -> dict | None:
    """Build a werk_staging dict if the record falls in a linked Werk-linking type group
    (werklink-D29). Else None.

    sector, htype and has_type (Werk linking): the sector number from the vocnet sector
    IRI (None if none), the CHO's first hierarchyType code (None if none), and every hasType value as
    delivered, in order (the literal, else the resource IRI). has_type_label: per hasType value, the prefLabel(s)
    of the record's Concept it references (concepts = the record's Concept list), else its literal; values with
    neither are skipped; order kept.

    dc_date and dc_issued (Werk linking): every dc:date (key date) and dcterms:issued (key
    issued) text as delivered, in order (_literal_texts); [] if none. dc_created stays the first plain-string
    dc:date (the name is historical).
    """
    htype = cho.get("hierarchyType") if isinstance(cho.get("hierarchyType"), str) else ""
    dc_types = [
        (v.get("$") or "").strip() for v in coerce_list(cho.get("dcType")) if isinstance(v, dict)
    ]
    group = type_group(htype, [t for t in dc_types if t])
    if group not in GROUP_CLASSES:
        return None

    title = ""
    tv = cho.get("title")
    if isinstance(tv, dict):
        title = (tv.get("$") or "").strip()
    elif isinstance(tv, list) and tv:
        first = tv[0]
        title = (first.get("$") or "").strip() if isinstance(first, dict) else ""

    dc_alt: list[str] = []
    for v in coerce_list(cho.get("alternative")):
        t = (v.get("$") or "").strip() if isinstance(v, dict) else ""
        if t:
            dc_alt.append(t)

    dc_created = ""
    for v in coerce_list(cho.get("date")):
        t = (v if isinstance(v, str) else "").strip()
        if t:
            dc_created = t
            break

    creator_uris: list[str] = []
    creator_lits: list[str] = []
    for v in coerce_list(cho.get("creator")):
        if not isinstance(v, dict):
            continue
        uri = (v.get("resource") or "").strip()
        lit = (v.get("$")        or "").strip()
        resolved = v.get(RESOLVED_KEY)
        if resolved:
            uri = resolved["iri"]   # draft 14: the IRI graph/mocho writes, not the participant's raw reference
        if uri:
            creator_uris.append(canonical_gnd(uri))  # one form per GND ID for linking (tgdk-D26)
        elif lit:
            creator_lits.append(lit)

    sector_match = _SECTOR_CODE_RE.search(sector or "")
    concept_labels: dict[str, list[str]] = {}
    for concept in coerce_list(concepts):
        if not isinstance(concept, dict):
            continue
        labels = [(pl.get("$") or "").strip() if isinstance(pl, dict) else str(pl).strip()
                  for pl in coerce_list(concept.get("prefLabel"))
                  if isinstance(pl, (dict, str))]
        for part in str(concept.get("about") or "").split():
            concept_labels.setdefault(part, [lbl for lbl in labels if lbl])
    has_type: list[str] = []
    has_type_label: list[str] = []
    for v in coerce_list(cho.get("hasType")):
        if isinstance(v, dict):
            literal = (v.get("$") or "").strip()
            resource = (v.get("resource") or "").strip()
            if literal or resource:
                has_type.append(literal or resource)
            labels = [lbl for part in resource.split() for lbl in concept_labels.get(part, [])]
            has_type_label.extend(labels or ([literal] if literal else []))

    obj_id = cho_uri.rsplit("/", 1)[-1]
    return {
        "ddb_obj_id":       obj_id,
        "cho_uri":          cho_uri,
        "target_class":     target_class,
        "dc_title":         title,
        "dc_alternative":   dc_alt,
        "dc_created":       dc_created,
        "creator_uris":     creator_uris,
        "creator_literals": creator_lits,
        "type_group":       group,
        "gnd_classes":      list(GROUP_CLASSES[group]),
        "sector":           int(sector_match.group(1)) if sector_match else None,
        "htype":            _first_htype(cho.get("hierarchyType")) or None,
        "has_type":         has_type,
        "has_type_label":   has_type_label,
        "dc_date":          _literal_texts(cho.get("date")),
        "dc_issued":        _literal_texts(cho.get("issued")),
    }


DC_SPATIAL_IRI = "http://purl.org/dc/elements/1.1/spatial"


def place_predicate(
    resource_raw: str,
    event_place_index: dict[str, str],
    lido_dispatch: dict[str, dict[str, str]],
    place_col: str,
) -> str:
    """The RDA Work place property for a spatial value that is an event's place, else "" (cls-D02 amendment).

    "" means: write the value as the generic loop does. A cell that only names dc:spatial counts as no
    role property, so the value keeps its usual predicate.
    """
    primary = resource_raw.split()[0] if resource_raw else ""
    lido_type = event_place_index.get(primary) if primary else None
    row = lido_dispatch.get(lido_type) if lido_type else None
    cell = (row or {}).get(place_col) or ""
    return "" if cell in ("", DC_SPATIAL_IRI) else cell


def _line_iris(line: str) -> tuple[str, str]:
    """Subject IRI and object IRI (or "") of one N-Quads line, without angle brackets."""
    subject, _pred, rest = line.split(" ", 2)
    obj = rest[1:rest.index(">")] if rest.startswith("<") else ""
    return (subject[1:-1] if subject.startswith("<") else ""), obj


def mocho_derivation_lines(lines: NQList, index: MochoIndex, graph_iri: str, ctr: Counter[str]) -> NQList:
    """One prov:wasDerivedFrom <urn:ddbedm:<id>> per GeMeA node IRI written in the record (Decision 31 point 4).

    Only nodes whose ID is an about of the record (index.derived); counts minted_<class>, the linked CHO
    IRIs of PhysicalThings as minted_physicalthing.
    """
    written: list[str] = []
    seen: set[str] = set()
    for line in lines:
        for iri in _line_iris(line):
            if iri in index.derived and iri not in seen:
                seen.add(iri)
                written.append(iri)
    out: NQList = []
    for iri in written:
        out.append(make_nq(f"<{iri}>", f"<{PROV_DERIVED}>", f"<{index.derived[iri]}>", graph_iri))
        segment = iri[len(GEMEA_BASE):].split("/", 1)[0]
        cls = segment if segment in MOCHO_NODE_SEGMENTS.values() else "physicalthing"
        ctr[f"minted_{cls}"] += 1
    return out


def resolved_publisher_stubs(publisher_vals: object, index: MochoIndex, graph_iri: str) -> NQList:
    """Agent node of each dcPublisher value resolved by draft 14 (the generic loop writes the link itself)."""
    lines: NQList = []
    for val in coerce_list(publisher_vals):
        resolved = val.get(RESOLVED_KEY) if isinstance(val, dict) else None
        if not resolved:
            continue
        ref = str(val.get("resource") or "")
        agent_nt = f"<{_sanitize_iri(index.terms.get(ref, ref))}>"
        lang = str(val.get("lang") or "").strip()
        escaped = _escape_literal(resolved["label"])
        lines.append(make_nq(agent_nt, f"<{RDF_TYPE}>", f"<{MOCHO_AGENT}>", graph_iri))
        lines.append(make_nq(agent_nt, f"<{RDFS_LABEL}>", f'"{escaped}"@{lang}' if lang else f'"{escaped}"',
                             graph_iri))
    return lines


def emit_mocho_triples(
    rdf: dict,
    cho_uri: str,
    ddb_uri: str,
    sector: str,
    mediatype: str,
    mediatype_class_map: dict,
    htype_map: dict,
    audio_type2class: dict,
    class_prop_align: PropAlign,
    lido_dispatch: dict,
    graph_iri: str,
    lang_coll: set[str] | None = None,
    mediatypes: list[str] | None = None,
    pt_cho_links: dict[str, str] | None = None,
    cho_override: dict | None = None,
    resolved_agents: dict[str, AgentDict] | None = None,
    view: object = None,
    speech_terms: tuple[str, ...] = (),
) -> tuple[NQList, str, str, dict]:
    """Emit all mocho-graph triples for one record (§6.3). Returns (lines, target_class, wemi, dispatch_flags).

    speech_terms (load_speech_subject_terms): a group-A audio record whose subject text holds one is typed
    aco:AudioManifestation, not mo:MusicalManifestation (draft 33); () turns the override off.

    view is the record's portal view block; its fields "Ausgabe" and "Erschienen in" are written on the object
    (draft 51), counted in dispatch_flags["view_fields"].

    Bare internal IDs get graph/mocho IRIs (Decision 31, draft 18): agent/, place/, concept/, physicalthing/<id>,
    or the CHO IRI for a PhysicalThing linked in pt_cho_links (physicalthing_id → cho_id); each such node
    gets prov:wasDerivedFrom its urn:ddbedm: node. Counters in dispatch_flags["mocho_iri"].

    mediatype is the one the class dispatch uses; mediatypes, if given, are all of the record's media types,
    each written as mocho:mediaType (cls-D52 decision 28). Without it only mediatype is written.

    cho_override, if given, is the ProvidedCHO to write (draft 14: agent values resolved by
    agent_resolution.resolve_agent_values); resolved_agents are the agent nodes of those values, keyed as
    resolve_agent looks them up, and take precedence over the record's own Agents.

    dispatch_flags includes "preds_all" and "preds_new" Counters (CURIEs) built during emission.
    """
    lines:     NQList  = []
    preds_all: Counter = Counter()
    preds_new: Counter = Counter()
    sani_ctr:  Counter = Counter()
    archival_ctr: Counter[str] = Counter()
    anyuri_ids = 0   # dc:identifier IRIs written as xsd:anyURI literals (draft 32 §G, cls-D76)
    internal_ids = 0   # dc:identifier internal IDs written as delivered plain literals (draft 32 §H)
    bare_id_to_uri = build_bare_id_index(rdf)            # urn:ddbedm: terms: time-span matching only
    mocho_index = build_mocho_id_index(rdf, pt_cho_links)   # graph/mocho terms (draft 18)
    iri_ctr: Counter[str] = Counter()
    iri_ctr["id_collision"] = mocho_index.collisions
    mocho_index.derived.pop(cho_uri, None)   # a table link to the record itself is no node of its own

    def _track(pred_iri: str) -> None:
        curie = _to_curie(pred_iri)
        preds_all[curie] += 1
        if any(pred_iri.startswith(ns) for ns in _NEW_NS):
            preds_new[curie] += 1

    def _track_nqlist(nqlist: NQList) -> None:
        for nq in nqlist:
            try:
                _track(nq.split("> <", 1)[1].split(">", 1)[0])
            except IndexError:
                pass

    cho: dict = rdf.get("ProvidedCHO") or {}
    if isinstance(cho, list):
        cho = cho[0] if cho else {}
    if cho_override is not None:
        cho = cho_override

    cho_nt      = f"<{cho_uri}>"
    htype       = (cho.get("hierarchyType") or "").strip() or None
    dctype_vals = coerce_list(cho.get("dcType"))

    # Subjects and Concepts are read before the class dispatch: the speech override needs them (draft 33)
    concepts_index: dict[str, dict] = {}
    for concept in coerce_list(rdf.get("Concept")):
        if not isinstance(concept, dict):
            continue
        about = (concept.get("about") or "").strip()
        if about:
            concepts_index[about] = concept

    subject_vals: list = []
    for skey in sorted(SUBJECT_KEYS):  # set order follows the hash seed; sorted keeps output byte-stable
        subject_vals.extend(coerce_list(cho.get(skey)))

    # ── Class dispatch ────────────────────────────────────────────────────────
    speech_subject = bool(speech_terms) and has_speech_term(subject_texts(subject_vals, concepts_index),
                                                            speech_terms)
    type_lines, target_class, wemi, dispatch_flags = retype_entities(
        sector, mediatype, htype, dctype_vals,
        cho_nt, mediatype_class_map, htype_map, audio_type2class, graph_iri,
        speech_subject=speech_subject,
    )
    lines.extend(type_lines)
    _track_nqlist(type_lines)

    # owl:sameAs link to original DDB URI (D22)
    lines.append(make_nq(cho_nt, f"<{OWL_SAMEAS}>", f"<{ddb_uri}>", graph_iri))
    _track(OWL_SAMEAS)

    # mocho:mediaType and mocho:sector as vocnet IRIs
    for mt in (mediatypes if mediatypes is not None else [mediatype]):
        if mt != "any":
            lines.append(make_nq(cho_nt, f"<{MOCHO_NS}mediaType>", f"<{mt}>", graph_iri))
            _track(MOCHO_NS + "mediaType")
    if sector != "any":
        lines.append(make_nq(cho_nt, f"<{MOCHO_NS}sector>", f"<{sector}>", graph_iri))
        _track(MOCHO_NS + "sector")

    # ── Build per-record indexes ───────────────────────────────────────────────
    agents_index: dict[str, AgentDict] = {}
    for agent in coerce_list(rdf.get("Agent")):
        if not isinstance(agent, dict):
            continue
        about = (agent.get("about") or "").strip()
        if about:
            agents_index[canonical_gnd(mint_bare_id("Agent", about))] = agent
    # no label keys: a name is matched once, before emission (draft 34 rule 7)
    agents_index.update(resolved_agents or {})

    event_participant_index: dict[str, set[str]] = {}   # participant → every LIDO type (draft 35)
    event_place_index: dict[str, str] = {}  # place resource -> LIDO event type (happenedAt)
    dc_rerouted: Counter[str] = Counter()   # DC agent IRIs moved to dcterms: (cls-D56 amendment)
    variant_ctr: Counter[str] = Counter()   # draft 28: canonical RDA properties written as object variants
    event_ctr: Counter[str] = Counter()     # contributor event types and properties (draft 35)
    place_col = _PLACE_COL.get((wemi, target_class), "")
    for event in coerce_list(rdf.get("Event")):
        if not isinstance(event, dict):
            continue
        ht = event.get("hasType") or {}
        if isinstance(ht, list):
            ht = ht[0] if ht else {}
        lido_type_uri = (ht.get("resource") or "").strip() if isinstance(ht, dict) else ""
        for p in coerce_list(event.get("P11_had_participant")):
            puri = (p.get("resource") or "").strip() if isinstance(p, dict) else ""
            if puri and lido_type_uri:
                event_participant_index.setdefault(puri, set()).add(lido_type_uri)
        for pl in coerce_list(event.get("happenedAt")):
            pluri = (pl.get("resource") or "").strip().split() if isinstance(pl, dict) else []
            if pluri and lido_type_uri:
                event_place_index[pluri[0]] = lido_type_uri

    places_index: dict[str, dict] = {}
    for place in coerce_list(rdf.get("Place")):
        if not isinstance(place, dict):
            continue
        about = (place.get("about") or "").strip()
        if about:
            places_index[about.split()[0]] = place

    # ── dc:title — dual-emit (props-mapping D4) ───────────────────────────────
    dc_title_iri = "http://purl.org/dc/elements/1.1/title"
    title_prop   = class_prop_align.get((target_class, dc_title_iri), "")
    for obj_nt in value_to_nt_obj(cho.get("title"), sani_ctr, lang_coll):
        lines.append(make_nq(cho_nt, f"<{dc_title_iri}>", obj_nt, graph_iri))
        _track(dc_title_iri)
        if title_prop and title_prop != dc_title_iri:
            lines.append(make_nq(cho_nt, f"<{title_prop}>", obj_nt, graph_iri))
            _track(title_prop)

    # ── Generic property loop ─────────────────────────────────────────────────
    dc_date_iri   = "http://purl.org/dc/elements/1.1/date"
    dcterms_iss   = "http://purl.org/dc/terms/issued"
    dcterms_ipart = "http://purl.org/dc/terms/isPartOf"
    _special_keys = frozenset({"creator", "contributor", "title"}) | SUBJECT_KEYS | _MOCHO_SKIP

    hastype_vals: list = coerce_list(cho.get("hasType"))

    for prop, val in cho.items():
        if prop in _special_keys:
            continue
        prop_iri = _DDBEDM_PROP.get(prop)
        if not prop_iri:
            continue
        target_prop = class_prop_align.get((target_class, prop_iri), prop_iri)
        if not target_prop:
            continue

        if prop_iri in (dc_date_iri, dcterms_iss):
            # Date normalisation (D15)
            for v in coerce_list(val):
                raw = (v if isinstance(v, str) else
                       (v.get("$") or "") if isinstance(v, dict) else "").strip()
                for normed in normalize_date(raw):
                    if normed:
                        lines.append(make_nq(cho_nt, f"<{target_prop}>",
                                             f'"{_escape_literal(normed)}"', graph_iri))
                        _track(target_prop)
            continue

        if prop_iri == dcterms_ipart:
            # isPartOf URI sanitisation
            pt_htypes = build_physical_thing_htypes(rdf)
            for obj_nt in value_to_nt_obj(val, sani_ctr):
                if not obj_nt.startswith("<"):
                    continue  # literal isPartOf skipped in mocho graph
                uri = obj_nt[1:-1]
                written = ""   # the IRI written; uri stays the DDB-item key form the RiC-O choice reads
                if not uri.startswith("http"):
                    if mocho_index.classes.get(uri) == "PhysicalThing" and uri in mocho_index.terms:
                        written = mocho_index.terms[uri]   # physicalthing/<id> or the linked CHO (draft 18)
                    if len(uri) == 32:
                        uri = DDB_ITEM_BASE + uri
                    else:
                        continue
                written = written or uri
                if written == cho_uri:
                    iri_ctr["pt_cho_self"] += 1   # the table links the parent to this record itself
                    continue
                if written in mocho_index.pt_linked:
                    iri_ctr["pt_cho_linked"] += 1
                # Archival level → archival level: RiC-O containment (tgdk-D11 decision 5, #17)
                link_pred = target_prop
                status = archival_link_status(htype, uri, ddb_uri, pt_htypes)
                if status == "rico":
                    link_pred = RICO_IS_DIRECTLY_INCLUDED_IN
                    archival_ctr["archival_link_rico"] += 1
                else:
                    if status == "unresolved":
                        archival_ctr["archival_link_unresolved"] += 1
                    link_pred = rda_object_variant(link_pred, variant_ctr)   # an IRI object (draft 28)
                lines.append(make_nq(cho_nt, f"<{link_pred}>", f"<{written}>", graph_iri))
                _track(link_pred)
            continue

        if prop == "spatial" and place_col:
            # Work-level record: an event's place takes the RDA Work column (cls-D02 amendment);
            # every other value is written as below, so no value is written twice.
            for v in coerce_list(val):
                pred = place_predicate((v.get("resource") or "").strip() if isinstance(v, dict) else "",
                                       event_place_index, lido_dispatch, place_col)
                for obj_nt in value_to_nt_obj(v, sani_ctr, lang_coll):
                    use = pred if pred and obj_nt.startswith("<") else target_prop
                    expanded = expand_mocho_obj_nt(obj_nt, mocho_index, iri_ctr)
                    if expanded is None:
                        continue
                    if expanded.startswith("<"):
                        use = rda_object_variant(use, variant_ctr)   # draft 28
                    lines.append(make_nq(cho_nt, f"<{use}>", expanded, graph_iri))
                    _track(use)
            continue

        for obj_nt in value_to_nt_obj(val, sani_ctr, lang_coll):
            if target_prop == DC_ID and obj_nt.startswith("<") and is_bare_id(obj_nt[1:-1]):
                # an internal ID is written as delivered, never as the minted GeMeA IRI (draft 32 §H point 2)
                lines.append(make_nq(cho_nt, f"<{DC_ID}>", f'"{_escape_literal(obj_nt[1:-1])}"', graph_iri))
                _track(DC_ID)
                internal_ids += 1
                continue
            expanded = expand_mocho_obj_nt(obj_nt, mocho_index, iri_ctr)
            if expanded is None:
                continue
            obj_nt = expanded
            pred = (rda_object_variant(iri_predicate(target_prop, dc_rerouted), variant_ctr)
                    if obj_nt.startswith("<") else target_prop)
            if pred == DC_ID and obj_nt.startswith("<"):
                # dc:identifier is a datatype property in MOCHO v2.0: an IRI object would be a DL error;
                # the tgdk-D26 pass rewrites IRI terms only, so the GND form is set here (§H point 1)
                obj_nt = f'"{_escape_literal(canonical_gnd(obj_nt[1:-1]))}"^^<{XSD_ANYURI}>'
                anyuri_ids += 1
            lines.append(make_nq(cho_nt, f"<{pred}>", obj_nt, graph_iri))
            _track(pred)

    # ── Special handlers ──────────────────────────────────────────────────────
    role_ctx = RoleCtx(wemi, sector, target_class)
    _creator_lines = emit_creator_triples(
        cho_nt, cho.get("creator"), agents_index, target_class, class_prop_align, graph_iri,
        mocho_index, iri_ctr, roles=role_ctx, variant_ctr=variant_ctr,
    )
    lines.extend(_creator_lines)
    _track_nqlist(_creator_lines)

    _contrib_lines = emit_contributor_triples(
        cho_nt, cho.get("contributor"),
        event_participant_index, lido_dispatch, target_class, wemi, graph_iri,
        mocho_index, agents_index, rerouted=dc_rerouted, ctr=iri_ctr, event_ctr=event_ctr, roles=role_ctx,
        variant_ctr=variant_ctr,
    )
    lines.extend(_contrib_lines)
    _track_nqlist(_contrib_lines)

    _pub_lines = resolved_publisher_stubs(cho.get("dcPublisher"), mocho_index, graph_iri)
    lines.extend(_pub_lines)
    _track_nqlist(_pub_lines)

    if subject_vals:
        _subject_lines = emit_subject_triples(cho_nt, subject_vals, concepts_index, graph_iri,
                                              mocho_index, iri_ctr)
        lines.extend(_subject_lines)
        _track_nqlist(_subject_lines)

    if hastype_vals:
        _hastype_lines = emit_hastype_triples(cho_nt, hastype_vals, concepts_index, graph_iri,
                                              mocho_index, iri_ctr)
        lines.extend(_hastype_lines)
        _track_nqlist(_hastype_lines)

    currentloc_vals = coerce_list(cho.get("currentLocation"))
    if currentloc_vals:
        _curloc_lines = emit_current_location_triples(
            cho_nt, currentloc_vals, places_index, graph_iri, mocho_index, iri_ctr,
        )
        lines.extend(_curloc_lines)
        _track_nqlist(_curloc_lines)

    # ── Aggregation & Place ───────────────────────────────────────────────────
    agg = rdf.get("Aggregation") or {}
    if isinstance(agg, list):
        agg = agg[0] if agg else {}
    _agg_lines = emit_aggregation_triples(agg, cho_nt, graph_iri, iri_ctr)
    lines.extend(_agg_lines)
    _track_nqlist(_agg_lines)

    _place_lines = emit_place_stubs(rdf.get("Place"), graph_iri, mocho_index)
    lines.extend(_place_lines)
    _track_nqlist(_place_lines)

    timespan_ctr: Counter[str] = Counter()
    _ts_lines = emit_object_timespans(rdf, cho_uri, sector, graph_iri, timespan_ctr, bare_id_to_uri)
    lines.extend(_ts_lines)
    _track_nqlist(_ts_lines)
    dispatch_flags["timespan"] = timespan_ctr

    view_ctr: Counter[str] = Counter()
    _view_lines = emit_view_field_triples(view, cho_nt, graph_iri, view_ctr)
    lines.extend(_view_lines)
    _track_nqlist(_view_lines)
    dispatch_flags["view_fields"] = view_ctr

    _prov_lines = mocho_derivation_lines(lines, mocho_index, graph_iri, iri_ctr)
    lines.extend(_prov_lines)
    _track_nqlist(_prov_lines)
    dispatch_flags["mocho_iri"] = {key: iri_ctr[key] for key in MOCHO_IRI_KEYS}
    dispatch_flags["contributor_event"] = {key: event_ctr[key] for key in CONTRIBUTOR_EVENT_KEYS}
    dispatch_flags["agent_roles"] = {"dispatch": role_ctx.dispatch, "values": role_ctx.values}

    dispatch_flags["preds_all"]     = preds_all
    dispatch_flags["dc_agent_iri_rerouted"] = dc_rerouted
    # draft 28: lines written with an object variant in place of the canonical RDA property, counted before the
    # tgdk-D26 pass below, which may drop a GND copy (gnd_scheme_duplicate_dropped)
    dispatch_flags["rda_object_variant"] = variant_ctr["rda_object_variant"]
    dispatch_flags["preds_new"]     = preds_new
    dispatch_flags["uri_sanitized"] = sani_ctr["uri_sanitized"]
    dispatch_flags["uri_split"]     = sani_ctr["uri_split"]
    dispatch_flags["uri_blank"]     = {rule: sani_ctr[rule] for rule in URI_BLANK_RULES}
    dispatch_flags["archival_link_rico"]       = archival_ctr["archival_link_rico"]
    dispatch_flags["archival_link_unresolved"] = archival_ctr["archival_link_unresolved"]
    dispatch_flags["dc_identifier_iri_as_anyuri"] = anyuri_ids
    dispatch_flags["dc_identifier_internal_id_as_literal"] = internal_ids

    # tgdk-D26: every GND entity IRI in graph/mocho as https, in one pass over the finished lines, so no
    # write path is missed and graph/ddbedm (written elsewhere) keeps DDB's form. A rewrite can make a line
    # equal to one already written; such a copy is dropped. Other repeated lines stay as they were.
    out: NQList = []
    seen: set[str] = set()
    from_rewrite: set[str] = set()
    rewritten_terms = dropped = 0
    for line in lines:
        new, n = canonical_gnd_line(line)
        rewritten_terms += n
        if new in seen and (n or new in from_rewrite):
            dropped += 1
            continue
        seen.add(new)
        if n:
            from_rewrite.add(new)
        out.append(new)
    dispatch_flags["gnd_scheme_rewritten"] = rewritten_terms
    dispatch_flags["gnd_scheme_duplicate_dropped"] = dropped
    return out, target_class, wemi, dispatch_flags
