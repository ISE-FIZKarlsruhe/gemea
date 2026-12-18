"""Agent resolution for graph/mocho (sprint-01 draft 14 `agent link table`, gemea #18).

Runs once per record, before emit_mocho_triples. It returns a copy of the ProvidedCHO whose creator, contributor
and dcPublisher values carry the resource graph/mocho writes, plus the agent nodes of resolved values. graph/ddbedm
and graph/prov keep reading the original record.

Order per value (spec 14-20261215 §B, §A; draft 34 `agent label name order` slots in before part A):
  0. split the resource with split_uri_value (draft 43 rules), not at every blank;
  1. drop a bare GND prefix (http(s)://d-nb.info/gnd/ with no ID); another IRI of the value is kept;
  2. a value left with no IRI: match its name against the record's event participants (hasMet → Event →
     P11_had_participant → Agent prefLabel), brackets dropped, lower case, "Last, First" → "First Last";
     exactly one participant → its reference;
  3. draft 34 amendment 3 (34-20261216 §I), rule C: a creator or contributor still without an IRI is matched
     against the $ text of the record's other creator, contributor and dcPublisher values that carry an IRI
     (as delivered, bare GND prefix dropped), cascade exact → comma_order → value_nb with name_keys on both
     sides; one target → that IRI as delivered on the first value carrying it, with the record's own Agent
     node; several → a literal that skips steps 3a and 4;
  3a. draft 34 (gemea #37): else the name is matched against the record's GND-with-ID and DDB-organisation
     Agents by the same cascade; one target → its about as delivered; a tie stays a literal and skips step 4.
     Narrow rule (amendment 3, replacing amendment 1 rule 3): a candidate is dropped only if the record uses
     its target only as a subject (dcSubject, dcTermsSubject, dcTermSubject), never as an agent (CHO creator,
     contributor, dcPublisher resource or P11_had_participant of any Event), the target is a check-digit
     GND ID, and it is not in the corpus agent set (--agent-uris); without --agent-uris nothing is dropped;
  4. a miss: the agent link table (--agent-links), keyed by the name with brackets dropped and whitespace
     collapsed; else a literal.

A resolved value is marked with RESOLVED_KEY = {"label": matched label, "iri": IRI for werk_staging,
"via": "event" (rule B), "record" (rule C), "label" (draft 34 name match) or "link" (part A)}.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from .agent_roles import (
    ROLE_KEY,
    RoleLookup,
    map_signal,
    parse_role_parts,
    stifter_option,
)
from .constants import AgentDict
from .utils import canonical_gnd, coerce_list, mint_mocho_node, split_uri_value

RESOLVED_KEY = "_resolved"
AGENT_KEYS = ("creator", "contributor", "dcPublisher")
LINK_KEYS = ("creator", "contributor")          # part A: creator and contributor values (Decision 19)
URI_FORMS = ("gnd_number", "gnd_hyphen", "ddb_org")
DEFAULT_LINK_FORMS = ("gnd_number", "ddb_org")  # gnd_hyphen waits for the precision gate (spec G3)

AGENT_RESOLUTION_KEYS = (
    "agent_bare_prefix_dropped",        # bare prefix parts removed from a resource
    "agent_bare_prefix_other_iri",      # values that kept another IRI after the drop
    "agent_bare_prefix_event_matched",  # values resolved to exactly one event participant
    "agent_bare_prefix_event_tie",      # values whose name matched two or more participants
    "agent_bare_prefix_kept_literal",   # values left a literal name after steps 2 and 3
    "agent_bare_prefix_empty_name",     # values with neither IRI nor name: nothing written
    "agent_link_t4_kept_literal",       # names with more than one corpus target (T4): literal
    "agent_link_form_skipped",          # T1 names whose uri_form is not loaded: literal
    "agent_link_unresolved",            # names in no tier of the table: literal
    "agent_resolved_duplicate",         # resolved values whose IRI the property already has
) + tuple(f"agent_link_resolved_{key}_{form}" for key in LINK_KEYS for form in URI_FORMS)

AGENT_LABEL_STEPS = ("exact", "comma_order", "value_nb")
# draft 35 `contributor event roles`: per contributor value with an IRI, by source (delivered, matched = draft 34
# name match, resolved = rule B or the link table)
CONTRIBUTOR_EVENT_KEYS = tuple(
    f"contributor_event_{kind}_{source}"
    for kind in ("none", "types_1", "types_2plus", "props_2plus")
    for source in ("delivered", "matched", "resolved")
)

SUBJECT_KEYS = ("dcSubject", "dcTermsSubject", "dcTermSubject")   # as delivered (prescan.py)

AGENT_LABEL_KEYS = tuple(
    k for prop in LINK_KEYS
    for k in (*(f"match_{prop}_{step}" for step in AGENT_LABEL_STEPS), f"tie_{prop}", f"miss_{prop}")
) + (
    "subject_only_dropped",              # candidates the narrow rule drops, once per record reaching the name match
    "subject_only_kept",                 # subject-only candidates the narrow rule keeps (0 without --agent-uris)
    *(f"subject_only_changed_{prop}" for prop in LINK_KEYS),   # values whose outcome or target the drop changed
    # amendment 3 rule C: the record's own agent values with an IRI, per step, and its ties
    *(f"record_match_{prop}_{step}" for prop in LINK_KEYS for step in AGENT_LABEL_STEPS),
    *(f"record_tie_{prop}" for prop in LINK_KEYS),
)

_BARE_GND_RE = re.compile(r"^https?://d-nb\.info/gnd/?$")
# link targets as build_agent_link_table.py accepts them (draft 34 rule 2)
_GND_ID_RE = re.compile(r"^https?://d-nb\.info/gnd/[0-9]+[0-9Xx]?(-[0-9Xx])?/?$")
# amendment 3 rule 2: a check-digit GND ID, matched on target_key (gnd_hyphen)
GND_HYPHEN_RE = re.compile(r"^https://d-nb\.info/gnd/[0-9]+[0-9Xx]?-[0-9Xx]$")
_DDB_ORG_RE = re.compile(r"^https?://www\.deutsche-digitale-bibliothek\.de/organization/[A-Z2-7]{32}/?$")
_BRACKETS_RE = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_SPACE_RE = re.compile(r"[ \t\n\r\f]+")   # the DuckDB \s of the saved queries, not Python's Unicode \s


@dataclass
class AgentLinks:
    """The agent link table as the transform uses it (--agent-links)."""

    labels: dict[str, tuple[str, str]] = field(default_factory=dict)   # T1 label → (uri, uri_form)
    t4: set[str] = field(default_factory=set)                          # labels with more than one target
    forms: frozenset[str] = frozenset(DEFAULT_LINK_FORMS)              # uri_forms that resolve
    build_info: dict[str, str] = field(default_factory=dict)


def is_link_target(uri: str) -> bool:
    """A GND IRI with an ID or a DDB organisation IRI (draft 14 target rule; draft 15 role sources 1 and 4)."""
    return bool(_GND_ID_RE.match(uri) or _DDB_ORG_RE.match(uri))


def is_bare_gnd(uri: str) -> bool:
    """True for the GND prefix without an ID."""
    return bool(_BARE_GND_RE.match(uri))


def participant_key(name: str) -> str:
    """Key of B step 2 (comma_order_nb): brackets dropped, lower case, whitespace collapsed, "Last, First" turned."""
    text = _SPACE_RE.sub(" ", _BRACKETS_RE.sub(" ", name.lower())).strip()
    if "," in text:
        last, first = text.split(",", 1)
        text = f"{first.strip()} {last.strip()}".strip()
    return text


def link_key(name: str) -> str:
    """Key of part A (spec G1): brackets dropped, whitespace collapsed; case and order kept."""
    return _SPACE_RE.sub(" ", _BRACKETS_RE.sub(" ", name)).strip()


def comma_order(name: str) -> str:
    """Lower case, whitespace collapsed, "Last, First" → "First Last" at the first comma."""
    text = _SPACE_RE.sub(" ", name.lower()).strip()
    if "," in text:
        last, first = text.split(",", 1)
        text = _SPACE_RE.sub(" ", f"{first.strip()} {last.strip()}").strip()
    return text


def name_keys(name: str) -> tuple[str, str, str]:
    """Draft 34 keys of a value: exact, comma_order, value_nb (brackets dropped, then comma_order)."""
    return name.strip(), comma_order(name), comma_order(_BRACKETS_RE.sub(" ", name))


def agent_label_keys(label: str) -> tuple[str, str, str]:
    """Draft 34 keys of an Agent label: exact, comma_order, comma_order (the label keeps its brackets)."""
    return label.strip(), comma_order(label), comma_order(label)


def target_key(uri: str) -> str:
    """One key per link target: GND as https, no trailing slash, a DDB organisation in its http form."""
    key = canonical_gnd(uri.strip()).rstrip("/")
    return key.replace("https://www.deutsche-digitale-bibliothek.de/", "http://www.deutsche-digitale-bibliothek.de/")


Candidate = tuple[str, str, list[tuple[str, str]]]


def _resource_targets(values: object) -> set[str]:
    """Target keys of every IRI part of the values' resources, as delivered."""
    keys: set[str] = set()
    for val in coerce_list(values):
        raw = str(val.get("resource") or "").strip() if isinstance(val, dict) else ""
        keys.update(target_key(part) for part in (split_uri_value(raw) if raw else []))
    return keys


def agent_targets(cho: dict[str, Any], rdf: dict[str, Any]) -> set[str]:
    """Amendment 1 rule 1: CHO creator, contributor, dcPublisher resources and every Event's participants."""
    keys: set[str] = set()
    for key in AGENT_KEYS:
        keys |= _resource_targets(cho.get(key))
    for event in coerce_list(rdf.get("Event")):
        if isinstance(event, dict):
            keys |= _resource_targets(event.get("P11_had_participant"))
    return keys


def subject_targets(cho: dict[str, Any]) -> set[str]:
    """Amendment 1 rule 2: the resources of dcSubject, dcTermsSubject and dcTermSubject."""
    keys: set[str] = set()
    for key in SUBJECT_KEYS:
        keys |= _resource_targets(cho.get(key))
    return keys


def split_candidates(
    cho: dict[str, Any], rdf: dict[str, Any], agent_uris: frozenset[str] | None,
) -> tuple[list[Candidate], list[Candidate], int]:
    """(kept, dropped, subject-only kept): the record's link-target Agents (draft 34 rule 2) split by the narrow
    rule (amendment 3 §I.2 rule 2); agent_uris holds the check-digit target keys of the corpus agent set."""
    subjects = subject_targets(cho) if agent_uris is not None else set()
    agents = agent_targets(cho, rdf) if subjects else set()
    kept: list[Candidate] = []
    dropped: list[Candidate] = []
    subject_only_kept = 0
    for agent in coerce_list(rdf.get("Agent")):
        if not isinstance(agent, dict):
            continue
        about = str(agent.get("about") or "").strip()
        if _GND_ID_RE.match(about) or _DDB_ORG_RE.match(about):
            target = target_key(about)
            entry = (about, target, _texts(agent.get("prefLabel")))
            if target in subjects and target not in agents:
                if GND_HYPHEN_RE.match(target) and target not in (agent_uris or frozenset()):
                    dropped.append(entry)
                    continue
                subject_only_kept += 1
            kept.append(entry)
    return kept, dropped, subject_only_kept


def label_candidates(
    cho: dict[str, Any], rdf: dict[str, Any], agent_uris: frozenset[str] | None = None,
) -> tuple[list[Candidate], list[Candidate]]:
    """(kept, dropped): (about as delivered, target key, prefLabels) of the record's link-target Agents."""
    kept, dropped, _ = split_candidates(cho, rdf, agent_uris)
    return kept, dropped


RecordValue = tuple[str, list[tuple[str, str]]]   # ($ text, [(IRI part as delivered, target key)])


def record_agent_values(cho: dict[str, Any]) -> list[RecordValue]:
    """Rule C inputs: the CHO's creator, contributor and dcPublisher values with an IRI, in AGENT_KEYS and record
    order, as delivered; bare GND prefix parts dropped."""
    out: list[RecordValue] = []
    for key in AGENT_KEYS:
        for val in coerce_list(cho.get(key)):
            if not isinstance(val, dict):
                continue
            raw = str(val.get("resource") or "").strip()
            parts = [p for p in (split_uri_value(raw) if raw else []) if not is_bare_gnd(p)]
            if parts:
                out.append((str(val.get("$") or ""), [(p, target_key(p)) for p in parts]))
    return out


def record_agent(target: str, rdf: dict[str, Any]) -> dict[str, Any] | None:
    """The first edm:RDF.Agent whose about has this target key, or None."""
    for agent in coerce_list(rdf.get("Agent")):
        if isinstance(agent, dict) and target_key(str(agent.get("about") or "")) == target:
            return agent
    return None


def rule_c(name: str, values: list[RecordValue], rdf: dict[str, Any]) -> tuple[str, str, str, str]:
    """Rule C (amendment 3 §I.2 rule 1): (outcome, IRI as delivered, node label, step); outcome match, tie or miss.

    The label is the record's Agent for the target (the label match_agent_label finds on it, else its first
    prefLabel); without one, the other value's $ text.
    """
    keys = name_keys(name)
    for i, step in enumerate(AGENT_LABEL_STEPS):
        if not keys[i]:
            continue
        targets: dict[str, tuple[str, str]] = {}
        for text, parts in values:
            if name_keys(text)[i] == keys[i]:
                for about, target in parts:
                    targets.setdefault(target, (about, text))
        if len(targets) == 1:
            target, (about, text) = next(iter(targets.items()))
            agent = record_agent(target, rdf)
            if agent is not None:
                labels = _texts(agent.get("prefLabel"))
                hit = match_agent_label(name, [(about, target, labels)])
                text = hit[2] if hit[0] == "match" else (labels[0][0] if labels else text)
            return "match", about, text, step
        if targets:
            return "tie", "", "", step
    return "miss", "", "", ""


def match_agent_label(name: str, candidates: list[Candidate]) -> tuple[str, str, str, str]:
    """Draft 34 cascade: (outcome, about, matched label, step); outcome is match, tie or miss.

    The first step with at least one target decides: one target → match, more → tie (rule 4).
    """
    value = name_keys(name)
    for i, step in enumerate(AGENT_LABEL_STEPS):
        if not value[i]:
            continue
        targets: dict[str, tuple[str, str]] = {}
        for about, target, labels in candidates:
            for text, _ in labels:
                if agent_label_keys(text)[i] == value[i]:
                    targets.setdefault(target, (about, text))
                    break
        if len(targets) == 1:
            about, text = next(iter(targets.values()))
            return "match", about, text, step
        if targets:
            return "tie", "", "", step
    return "miss", "", "", ""


def _texts(value: object) -> list[tuple[str, str]]:
    """(text, lang) of each prefLabel entry, string or dict."""
    out = []
    for entry in coerce_list(value):
        if isinstance(entry, dict):
            text = str(entry.get("$") or "").strip()
            lang = str(entry.get("lang") or "").strip()
        else:
            text, lang = str(entry or "").strip(), ""
        if text:
            out.append((text, lang))
    return out


def event_participants(cho: dict, rdf: dict) -> dict[str, list[str]]:
    """Participant reference → its prefLabels, for every participant of every event the CHO's hasMet names."""
    met = {part for v in coerce_list(cho.get("hasMet")) if isinstance(v, dict)
           for part in str(v.get("resource") or "").split()}
    refs: list[str] = []
    for event in coerce_list(rdf.get("Event")):
        if not isinstance(event, dict) or not set(str(event.get("about") or "").split()) & met:
            continue
        for p in coerce_list(event.get("P11_had_participant")):
            ref = str(p.get("resource") or "").strip() if isinstance(p, dict) else ""
            if ref and ref not in refs:
                refs.append(ref)
    labels: dict[str, list[str]] = {ref: [] for ref in refs}
    for agent in coerce_list(rdf.get("Agent")):
        if not isinstance(agent, dict):
            continue
        about = str(agent.get("about") or "").strip()
        if about in labels:
            labels[about].extend(text for text, _ in _texts(agent.get("prefLabel")))
    return labels


def participant_event_types(cho: dict, rdf: dict) -> dict[str, set[str]]:
    """Participant reference → the LIDO types of the events the CHO's hasMet names (draft 15 Stifter tiebreak)."""
    met = {part for v in coerce_list(cho.get("hasMet")) if isinstance(v, dict)
           for part in str(v.get("resource") or "").split()}
    types: dict[str, set[str]] = {}
    for event in coerce_list(rdf.get("Event")):
        if not isinstance(event, dict) or not set(str(event.get("about") or "").split()) & met:
            continue
        ht = event.get("hasType") or {}
        ht = ht[0] if isinstance(ht, list) and ht else ht
        lido = str(ht.get("resource") or "").strip() if isinstance(ht, dict) else ""
        for p in coerce_list(event.get("P11_had_participant")):
            ref = str(p.get("resource") or "").strip() if isinstance(p, dict) else ""
            if ref and lido:
                types.setdefault(ref, set()).add(lido)
    return types


def attach_roles(values: list, cho: dict, rdf: dict, roles: RoleLookup) -> None:
    """Draft 15: put the role result of each named value under ROLE_KEY (A1–A5, with the record-level choices)."""
    raw_htype = cho.get("hierarchyType")
    htype = raw_htype if isinstance(raw_htype, str) else ""
    dc_types = [str(v.get("$") or "") if isinstance(v, dict) else str(v) for v in coerce_list(cho.get("dcType"))]
    signal = map_signal(htype, dc_types)
    participants: dict[str, list[str]] | None = None
    types: dict[str, set[str]] | None = None
    for val in values:
        if not isinstance(val, dict):
            continue
        name = str(val.get("$") or "").strip()
        if not name:
            continue
        option = None
        if "(Stifter)" in name:   # rule 8: the event of the same agent, matched by name (comma_order_nb)
            if participants is None:
                participants, types = event_participants(cho, rdf), participant_event_types(cho, rdf)
            hits, _ = match_participant(name, participants)
            option = stifter_option(set().union(*[(types or {}).get(ref, set()) for ref in hits]) if hits else set())
        role = parse_role_parts(name, roles, signal, option)
        role["literals"] = [(name, str(val.get("lang") or "").strip())] if role["keep_literal"] else []
        role["merged"] = []
        val[ROLE_KEY] = role


def match_participant(name: str, participants: dict[str, list[str]]) -> tuple[list[str], str]:
    """The participants whose label matches name at participant_key, and the first matching label."""
    key = participant_key(name)
    if not key:
        return [], ""
    hits: list[str] = []
    first = ""
    for ref, labels in participants.items():
        for label in labels:
            if participant_key(label) == key:
                hits.append(ref)
                first = first or label
                break
    return hits, first


def _agent_dict(about: str, label: str, lang: str) -> AgentDict:
    entry: dict[str, str] = {"$": label}
    if lang:
        entry["lang"] = lang
    return {"about": about, "prefLabel": [entry]}


def _lookup_link(key: str, name: str, links: AgentLinks | None, ctr: Counter[str]) -> tuple[str, str] | None:
    """Part A: (uri, label) for a T1 name whose uri_form is loaded, else None (counted)."""
    if links is None:
        return None
    lookup = link_key(name)
    hit = links.labels.get(lookup)
    if hit is None:
        ctr["agent_link_t4_kept_literal" if lookup in links.t4 else "agent_link_unresolved"] += 1
        return None
    uri, form = hit
    if form not in links.forms:
        ctr["agent_link_form_skipped"] += 1
        return None
    ctr[f"agent_link_resolved_{key}_{form}"] += 1
    return canonical_gnd(uri), lookup


def _merge_role(dup: dict, ref: str, values: list) -> None:
    """Draft 15: a resolved value merged into one that already has its IRI hands over its role and literal."""
    role = dup.get(ROLE_KEY)
    if not role:
        return
    key = target_key(ref)
    for val in values:
        if isinstance(val, dict) and key in {target_key(p) for p in str(val.get("resource") or "").split()}:
            val.setdefault(ROLE_KEY, {"rows": [], "keep_literal": False, "has_role_part": False, "on_hold": False,
                                      "deferred": False, "unmatched": False, "literals": [], "merged": []})
            val[ROLE_KEY]["merged"].append(role)
            return


def resolve_agent_values(
    cho: dict, rdf: dict, links: AgentLinks | None, ctr: Counter[str], label_ctr: Counter[str] | None = None,
    roles: RoleLookup | None = None, agent_uris: frozenset[str] | None = None,
) -> tuple[dict, dict[str, AgentDict]]:
    """The CHO copy for graph/mocho and the agent nodes of resolved values, keyed as resolve_agent looks them up.

    label_ctr receives the draft 34 counters (AGENT_LABEL_KEYS), one per value in its scope.
    """
    out = dict(cho)
    agents: dict[str, AgentDict] = {}
    participants: dict[str, list[str]] | None = None
    candidates: list[Candidate] | None = None
    dropped: list[Candidate] = []
    own_values: list[RecordValue] | None = None   # rule C inputs, as delivered, built once per record
    lctr = label_ctr if label_ctr is not None else Counter()
    for key in AGENT_KEYS:
        if key not in cho:
            continue
        values = []
        seen: set[str] = set()   # IRIs the property already has (canonical_gnd), for one line per IRI
        resolved: list[tuple[dict, str, str]] = []
        for val in coerce_list(cho.get(key)):
            if not isinstance(val, dict):
                values.append(val)
                continue
            new = dict(val)
            raw = str(val.get("resource") or "").strip()
            name = str(val.get("$") or "").strip()
            parts = split_uri_value(raw) if raw else []
            bare = [p for p in parts if is_bare_gnd(p)]
            parts = [p for p in parts if not is_bare_gnd(p)]
            if raw:
                new["resource"] = " ".join(parts)
            seen.update(target_key(p) for p in parts)
            if bare:
                ctr["agent_bare_prefix_dropped"] += len(bare)
                if parts:
                    ctr["agent_bare_prefix_other_iri"] += 1
                elif not name:
                    ctr["agent_bare_prefix_empty_name"] += 1
                    continue   # neither IRI nor name: the value is not written
                else:
                    if participants is None:
                        participants = event_participants(cho, rdf)
                    hits, label = match_participant(name, participants)
                    if len(hits) == 1:
                        ctr["agent_bare_prefix_event_matched"] += 1
                        new["resource"] = hits[0]
                        resolved.append((new, label, "event"))
                        values.append(new)
                        continue
                    if len(hits) > 1:
                        ctr["agent_bare_prefix_event_tie"] += 1
            if not parts and name and key in LINK_KEYS:
                if own_values is None:
                    own_values = record_agent_values(cho)
                outcome, about, label, step = rule_c(name, own_values, rdf)
                if outcome == "match":
                    lctr[f"record_match_{key}_{step}"] += 1
                    new["resource"] = about
                    resolved.append((new, label, "record"))
                    values.append(new)
                    continue
                if outcome == "tie":   # the record's own values name several targets: literal (G2)
                    lctr[f"record_tie_{key}"] += 1
                    if bare:
                        ctr["agent_bare_prefix_kept_literal"] += 1
                    values.append(new)
                    continue
                if candidates is None:
                    candidates, dropped, kept_subject_only = split_candidates(cho, rdf, agent_uris)
                    lctr["subject_only_dropped"] += len(dropped)
                    lctr["subject_only_kept"] += kept_subject_only
                outcome, about, label, step = match_agent_label(name, candidates)
                if dropped:
                    before = match_agent_label(name, candidates + dropped)
                    if (before[0], before[1]) != (outcome, about):
                        lctr[f"subject_only_changed_{key}"] += 1
                if outcome == "match":
                    lctr[f"match_{key}_{step}"] += 1
                    new["resource"] = about
                    resolved.append((new, label, "label"))
                    values.append(new)
                    continue
                lctr[f"{outcome}_{key}"] += 1
                if outcome == "tie":   # the record itself names several targets: no link table (G2)
                    if bare:
                        ctr["agent_bare_prefix_kept_literal"] += 1
                    values.append(new)
                    continue
                hit = _lookup_link(key, name, links, ctr)
                if hit:
                    new["resource"] = hit[0]
                    resolved.append((new, hit[1], "link"))
                    values.append(new)
                    continue
            if bare and not parts:
                ctr["agent_bare_prefix_kept_literal"] += 1
            values.append(new)
        if roles is not None and key in LINK_KEYS:
            attach_roles(values, cho, rdf, roles)
        for new, label, via in resolved:
            ref = new["resource"]
            if target_key(ref) in seen:
                ctr["agent_resolved_duplicate"] += 1
                values = [v for v in values if v is not new]
                _merge_role(new, ref, values)
                continue
            seen.add(target_key(ref))
            new[RESOLVED_KEY] = {"label": label, "iri": mint_mocho_node("Agent", ref) or ref, "via": via}
            # rule C: the record's own Agent node for the target, unchanged (its rdfs:label lines stay as delivered)
            own = record_agent(target_key(ref), rdf) if via == "record" else None
            node = own if own is not None else _agent_dict(ref, label, str(new.get("lang") or "").strip())
            agents[ref] = node
            agents[canonical_gnd(ref)] = node
        out[key] = values
    return out, agents
