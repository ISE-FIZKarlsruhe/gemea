"""Core transform: orchestrates per-record triple emission."""

from __future__ import annotations

from collections import Counter

from .agent_resolution import (
    AGENT_LABEL_KEYS,
    AGENT_RESOLUTION_KEYS,
    AgentLinks,
    resolve_agent_values,
)
from .agent_roles import RoleLookup
from .constants import (
    GRAPH_DDBEDM,
    GRAPH_LANG_TITLE,
    GRAPH_MOCHO,
    GRAPH_PROV,
    MT007_IRI,
    PROV_COUNTER_KEYS,
    NQList,
    PropAlign,
)
from .emitters import (
    emit_ddbedm_triples,
    emit_mocho_triples,
    emit_prov_triples,
    rdf_with_view_event_types,
    werk_staging_row,
)
from .loaders import default_schema_tokens
from .utils import (
    URI_BLANK_RULES,
    SchemaTokens,
    _extract_mediatype_sector,
    coerce_list,
    dispatch_mediatype,
    get_object_id,
    make_nq,
    mint_bare_id,
    mint_cho_uri,
)

_DCTERMS_LANGUAGE = "http://purl.org/dc/terms/language"
_ISO639_2_BASE    = "http://id.loc.gov/vocabulary/iso639-2/"


def transform_record(
    record: dict,
    ids_set: set[str] | None,
    mediatype_class_map: dict,
    htype_map: dict,
    audio_type2class: dict,
    class_prop_align: PropAlign,
    lido_dispatch: dict,
    emitted_entities: dict[str, str] | None = None,
    pt_cho_links: dict[str, str] | None = None,
    agent_links: AgentLinks | None = None,
    role_lookup: RoleLookup | None = None,
    speech_terms: tuple[str, ...] = (),
    ereignis_lookup: dict[str, str] | None = None,
    *,
    tokens: SchemaTokens | None = None,
    skip_prov_facts: bool = False,
    agent_uris: frozenset[str] | None = None,
) -> tuple[dict[str, NQList], dict | None, dict, dict]:
    """Transform one JSONL record into per-graph N-Quads lists (§7.1).

    Returns (streams, werk_row, dispatch_info, pred_info).
    streams is empty dict when record is filtered by IDs.
    speech_terms: load_speech_subject_terms(audio_type2class.json); every caller passes them, () turns the
    draft 33 speech override off.
    dispatch_info: {"target_class", "wemi", "htype_used", "fallback", "audio_speech_override", "is_mt007",
                    "mediatype"}
    pred_info: {"ddbedm_classes", "ddbedm_preds", "mocho_preds_all", "mocho_preds_new",
                "lang_tag_invalid", "view_fields", "event_type_view"} — Counters, plus the uri_* and coord_* counts
    ereignis_lookup, if given, types the events of an all-"Unknown event" record from the view field "Ereignis"
    for graph/mocho only (draft 45); None runs no derivation.
    tokens: the schema token table (draft 39 rule 4); None loads DEFAULT_SCHEMA_TOKENS once.
    skip_prov_facts: True in a worker with --prov-db, whose prescan holds the shared prov facts (rule 8).
    Raises UnknownSourceTypeError for a source type not in the table; the caller stops the run.
    """
    obj_id = get_object_id(record)
    if obj_id is None:
        raise ValueError("Cannot extract object ID from record")

    if ids_set is not None and obj_id not in ids_set:
        return {}, None, {}, {}

    rdf = record["edm"]["RDF"]
    cho: dict = rdf.get("ProvidedCHO") or {}
    if isinstance(cho, list):
        cho = cho[0] if cho else {}

    about_str = (cho.get("about") or "").strip()
    ddb_uri   = mint_bare_id("ProvidedCHO", (about_str.split()[0] if about_str else obj_id))
    cho_uri = mint_cho_uri(obj_id)

    mediatypes, sector = _extract_mediatype_sector(rdf.get("Concept"))
    mediatype = dispatch_mediatype(mediatypes)   # cls-D52 decision 28: fixed precedence, not node order
    is_mt007 = (mediatype == MT007_IRI)

    streams: dict[str, NQList] = {}
    lang_coll: set[str] = set()
    # Dropped tag parts are counted in the ddbedm pass only: it sees every CHO field
    # the mocho pass sees, so counting in both would count each tag twice.
    lang_invalid: Counter[str] = Counter()
    # Unmapped-key fallback and dcTermSubject audit counters (gemea #14)
    unmapped:      Counter[str] = Counter()
    text_kept:     Counter[str] = Counter()   # draft 42: values with resource and text, text kept
    unemittable:   Counter[str] = Counter()
    subject_extra: Counter[str] = Counter()

    # Streams [1] and [4] always run, including mt007 (faithfulness + audit trail)
    ddbedm_lines, ddbedm_classes, ddbedm_preds, ddbedm_sani = emit_ddbedm_triples(
        rdf, GRAPH_DDBEDM, lang_coll, emitted=emitted_entities, lang_invalid=lang_invalid,
        unmapped=unmapped, unemittable=unemittable, subject_extra=subject_extra, text_kept=text_kept,
        obj_id=obj_id,
    )
    streams["ddbedm"] = ddbedm_lines
    prov_ctr: Counter[str] = Counter()
    streams["prov"]   = emit_prov_triples(record, ddb_uri, GRAPH_PROV, emitted=emitted_entities,
                                          counters=prov_ctr, tokens=tokens or default_schema_tokens(),
                                          skip_facts=skip_prov_facts)

    # Stream [2] mocho runs for every record, mt007 included (cls-D52 decision 19, D15 amendment);
    # stream [3] werk still skips mt007 until transform Decision 30.
    werk_row: dict | None = None
    dispatch_info: dict = {"target_class": "", "wemi": "", "htype_used": False,
                           "fallback": False, "is_mt007": is_mt007, "mediatype": mediatype,
                           "multi_mediatype": len(mediatypes) > 1,
                           "provider_isil_unparsed": prov_ctr["provider_isil_unparsed"],
                           **{key: prov_ctr[key] for key in PROV_COUNTER_KEYS}}
    # draft 14: creator, contributor and dcPublisher values resolved once; graph/mocho and werk_staging read
    # the copy, graph/ddbedm and graph/prov (above) the record as delivered
    agent_ctr: Counter[str] = Counter()
    label_ctr: Counter[str] = Counter()   # draft 34: name matches against the record's Agents
    # draft 45: graph/mocho reads the events typed from "Ereignis" (tgdk-D24); graph/ddbedm, graph/prov and
    # werk_staging the record as delivered
    ev_ctr: Counter[str] = Counter()
    mocho_rdf = (rdf if ereignis_lookup is None
                 else rdf_with_view_event_types(rdf, record.get("view"), ereignis_lookup, ev_ctr))
    # draft 34 amendment 3: rule C, then the narrow rule against the corpus agent set (agent_uris)
    mocho_cho, resolved_agents = resolve_agent_values(cho, mocho_rdf, agent_links, agent_ctr, label_ctr,
                                                      roles=role_lookup, agent_uris=agent_uris)
    mocho_lines, target_class, wemi, dflags = emit_mocho_triples(
        mocho_rdf, cho_uri, ddb_uri, sector, mediatype,
        mediatype_class_map, htype_map, audio_type2class,
        class_prop_align, lido_dispatch, GRAPH_MOCHO,
        lang_coll=lang_coll, mediatypes=mediatypes, pt_cho_links=pt_cho_links,
        cho_override=mocho_cho, resolved_agents=resolved_agents,
        view=record.get("view"), speech_terms=speech_terms,
    )
    streams["mocho"] = mocho_lines
    if not is_mt007:
        werk_row = werk_staging_row(cho_uri, mocho_cho, target_class, sector, rdf.get("Concept"))
    mocho_preds_all  = dflags.pop("preds_all",      Counter())
    mocho_preds_new  = dflags.pop("preds_new",      Counter())
    mocho_uri_sani   = dflags.pop("uri_sanitized",  0)
    mocho_uri_split  = dflags.pop("uri_split",      0)
    mocho_uri_blank  = dflags.pop("uri_blank",      {})
    timespan         = dflags.pop("timespan",       Counter())
    mocho_iri        = dflags.pop("mocho_iri",      {})
    contributor_event = dflags.pop("contributor_event", {})
    agent_roles      = dflags.pop("agent_roles",    {"dispatch": Counter(), "values": Counter()})
    view_fields      = dflags.pop("view_fields",    Counter())
    dispatch_info.update({"target_class": target_class, "wemi": wemi, **dflags})

    if lang_coll:
        ddb_nt = f"<{ddb_uri}>"
        lang_title_lines: NQList = []
        for orig_lang in sorted(lang_coll):
            if not orig_lang:
                continue
            lang_title_lines.append(make_nq(
                ddb_nt,
                f"<{_DCTERMS_LANGUAGE}>",
                f"<{_ISO639_2_BASE}{orig_lang}>",
                GRAPH_LANG_TITLE,
            ))
        if lang_title_lines:
            streams[GRAPH_LANG_TITLE] = lang_title_lines

    pred_info: dict = {
        "ddbedm_classes":   ddbedm_classes,
        "ddbedm_preds":     ddbedm_preds,
        "mocho_preds_all":  mocho_preds_all,
        "mocho_preds_new":  mocho_preds_new,
        "uri_sanitized":    ddbedm_sani["uri_sanitized"]  + mocho_uri_sani,
        "uri_split":        ddbedm_sani["uri_split"]      + mocho_uri_split,
        "uri_about_split":  ddbedm_sani["uri_about_split"],
        "uri_blank":        {rule: ddbedm_sani[rule] + mocho_uri_blank.get(rule, 0) for rule in URI_BLANK_RULES},
        "timespan":         timespan,
        "mocho_iri":        mocho_iri,
        "agent_resolution": {key: agent_ctr[key] for key in AGENT_RESOLUTION_KEYS},
        "agent_label":      {key: label_ctr[key] for key in AGENT_LABEL_KEYS},
        "contributor_event": contributor_event,
        "agent_roles":      agent_roles,   # draft 15: {"dispatch": Counter, "values": Counter}, keyed as RoleCtx
        "view_fields":      view_fields,
        "event_type_view":  ev_ctr,
        "coord_invalid":      ddbedm_sani["coord_invalid"],
        "coord_out_of_range": ddbedm_sani["coord_out_of_range"],
        "lang_tag_invalid": lang_invalid,
        "ddbedm_unmapped_keys":        unmapped,
        "ddbedm_unmapped_unemittable": unemittable,
        "ddbedm_text_with_resource":   text_kept,
        "ddbedm_dcTermSubject_extra":  subject_extra,
    }
    return streams, werk_row, dispatch_info, pred_info
