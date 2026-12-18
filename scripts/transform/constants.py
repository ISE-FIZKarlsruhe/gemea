"""Constants: IRIs, prefix tables, dispatch tables, path defaults, and type aliases."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Dict, List, Tuple

# ─── Paths ────────────────────────────────────────────────────────────────────

SCRIPT_DIR  = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parents[1]   # scripts/transform/ → scripts/ → project root (gemea)
CONFIG_DIR  = PROJECT_DIR / "config" / "transform"

# The Goethe-Faust test corpus stays in the goethe-faust repo, by default a sibling checkout.
GOETHE_FAUST_DIR = Path(os.environ.get("GOETHE_FAUST_DIR", PROJECT_DIR.parent / "goethe-faust"))

DEFAULT_JSONL        = GOETHE_FAUST_DIR / "data" / "items-all-goethe-faust.json"
DEFAULT_IDS          = GOETHE_FAUST_DIR / "data" / "ids-all-goethe-faust.txt"
DEFAULT_ALIGNMENT    = CONFIG_DIR / "lookup_class_prop_alignment.csv"
DEFAULT_LIDO         = CONFIG_DIR / "lido_event_types.csv"
DEFAULT_EREIGNIS     = CONFIG_DIR / "lookup_ereignis_event_type.csv"   # draft 45: "Ereignis" label → LIDO type
DEFAULT_ROLE_LOOKUP  = CONFIG_DIR / "lookup_agent_role.csv"
DEFAULT_HTYPE        = CONFIG_DIR / "lookup_htype_doco_rico.csv"
DEFAULT_MEDIATYPE    = CONFIG_DIR / "lookup_mediatype_class.csv"
DEFAULT_AUDIO        = CONFIG_DIR / "audio_type2class.json"
DEFAULT_SCHEMA_TOKENS = PROJECT_DIR / "data" / "reference" / "ddb-source-schema-tokens.csv"   # draft 39 rule 4

# werk_staging columns in table order; new columns are appended so SELECT * readers keep their positions
WERK_STAGING_COLUMNS = (
    "ddb_obj_id", "cho_uri", "target_class", "dc_title", "dc_alternative", "dc_created",
    "creator_uris", "creator_literals", "type_group", "gnd_classes", "sector", "htype",
    "has_type", "has_type_label", "dc_date", "dc_issued",
)
DEFAULT_OUTPUT_BASE  = PROJECT_DIR / "output" / "transform"

# ─── Type aliases ─────────────────────────────────────────────────────────────

NQuad     = str
NQList    = List[NQuad]
PropAlign = Dict[Tuple[str, str], str]   # (target_class, edm_prop) → target_prop_iri
AgentDict = Dict[str, object]

# ─── Named graphs ─────────────────────────────────────────────────────────────

GRAPH_DDBEDM     = "https://gemea.ise.fiz-karlsruhe.de/graph/ddbedm"
GRAPH_MOCHO      = "https://gemea.ise.fiz-karlsruhe.de/graph/mocho"
GRAPH_PROV       = "https://gemea.ise.fiz-karlsruhe.de/graph/prov"
GRAPH_LANG_TITLE = "https://gemea.ise.fiz-karlsruhe.de/graph/lang-title"

# ─── URI bases ────────────────────────────────────────────────────────────────

GEMEA_BASE    = "https://gemea.ise.fiz-karlsruhe.de/mocho/"
DDB_ITEM_BASE = "http://www.deutsche-digitale-bibliothek.de/item/"
DDB_BASE           = "http://www.deutsche-digitale-bibliothek.de"
DDB_API_BASE       = "https://api.deutsche-digitale-bibliothek.de/2/"
DDBEDM_NS          = "http://www.deutsche-digitale-bibliothek.de/edm/"

# ─── Vocab prefixes ───────────────────────────────────────────────────────────

_MEDIATYPE_PREFIX = "http://ddb.vocnet.org/medientyp/"
_SECTOR_PREFIX    = "http://ddb.vocnet.org/sparte/"
_HTYPE_PREFIX     = "http://ddb.vocnet.org/hierarchietyp/"
MT007_IRI         = "http://ddb.vocnet.org/medientyp/mt007"
# Sectors whose htype decides the class (dispatch §1.1: sectors 1 and 2). Used for a record without a
# media type, which has no row of its own (cls-D52 decision 29).
HTYPE_SECTORS: frozenset[str] = frozenset({
    "http://ddb.vocnet.org/sparte/sparte001", "http://ddb.vocnet.org/sparte/sparte002",
})
# cls-D52 decision 28: a record with several media types is dispatched by this fixed order, not by node
# order (Text before Image; only mt003 + mt002 occurs in the corpus, the rest is a guard).
MEDIATYPE_PRECEDENCE: tuple[str, ...] = tuple(
    _MEDIATYPE_PREFIX + code for code in ("mt003", "mt002", "mt001", "mt005", "mt010", "mt007")
)

# ─── Ontology namespaces ──────────────────────────────────────────────────────

EDM_NS   = "http://www.europeana.eu/schemas/edm/"
GNDO_NS  = "https://d-nb.info/standards/elementset/gnd#"
# graph/mocho writes every GND entity IRI with https; graph/ddbedm keeps DDB's form.
GND_HTTP  = "http://d-nb.info/gnd/"
GND_HTTPS = "https://d-nb.info/gnd/"
CIDOC_NS = "http://www.cidoc-crm.org/cidoc-crm/"
# MOCHO v2.0 term namespace (cls-D27 amendments 1–4); the ontology IRI and versionIRI are not written here.
MOCHO_NS = "https://w3id.org/mocho#"
# Object property to the vocnet concept (gemea #25): ddb:hierarchyType is an owl:DatatypeProperty.
MOCHO_HIERARCHY_TYPE = MOCHO_NS + "hierarchyType"
WGS84_NS = "http://www.w3.org/2003/01/geo/wgs84_pos#"

# ─── Ontology IRIs ────────────────────────────────────────────────────────────

RDF_TYPE        = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
RDFS_LABEL      = "http://www.w3.org/2000/01/rdf-schema#label"
OWL_SAMEAS      = "http://www.w3.org/2002/07/owl#sameAs"
SKOS_PREF_LABEL = "http://www.w3.org/2004/02/skos/core#prefLabel"
SKOS_CONCEPT    = "http://www.w3.org/2004/02/skos/core#Concept"
DCTERMS_SOURCE  = "http://purl.org/dc/terms/source"
FOAF_THUMBNAIL  = "http://xmlns.com/foaf/0.1/thumbnail"
FOAF_ORG        = "http://xmlns.com/foaf/0.1/Organization"
FOAF_NAME       = "http://xmlns.com/foaf/0.1/name"
EDM_DATA_PROVIDER = EDM_NS + "dataProvider"
EDM_HAS_TYPE      = EDM_NS + "hasType"
EDM_BEGIN         = EDM_NS + "begin"
EDM_END           = EDM_NS + "end"
EDM_TIMESPAN      = EDM_NS + "TimeSpan"
MOCHO_HAS_TIMESPAN = MOCHO_NS + "hasTimeSpan"

# Portal view fields written on the object in graph/mocho as plain literals (sprint-01 draft 51), with the RDA
# datatype variants MOCHO v2.0 declares: rdam:P30107 "has edition statement" (cls-D69) and rdam:P30020 "is part
# of manifestation" (cls-D71). Field id → (run-stats key under records, predicate IRI).
# Draft 28 (cls-D30): a canonical RDA element property with an IRI object is written as its object variant
# (…/Elements/<set>/object/P<n>); literals keep the canonical IRI.
RDA_ELEMENT_RE = re.compile(r"^http://rdaregistry\.info/Elements/([waemi])/(P\d+)$")
RDAM_DT_EDITION_STATEMENT     = "http://rdaregistry.info/Elements/m/datatype/P30107"
RDAM_DT_PART_OF_MANIFESTATION = "http://rdaregistry.info/Elements/m/datatype/P30020"
VIEW_FIELD_PROPS: dict[str, tuple[str, str]] = {
    "flex_bibl_005": ("view_edition", RDAM_DT_EDITION_STATEMENT),       # "Ausgabe"
    "flex_bibl_004": ("view_part_of", RDAM_DT_PART_OF_MANIFESTATION),   # "Erschienen in"
}

# Origin events whose time span the object gets through mocho:hasTimeSpan (cls-D15 third amendment): production,
# creation, publication; LIDO concept URIs and the eventType aliases DDB delivers. Photography is the fallback
# when no origin event gives a time span (cls-D15 fifth amendment). Prescan reads its two sets from here.
_LIDO = "http://terminology.lido-schema.org/"
LIDO_CREATED: frozenset[str] = frozenset({_LIDO + "lido00012", _LIDO + "eventType/creation", _LIDO + "lido00007"})
LIDO_ISSUED: frozenset[str] = frozenset({_LIDO + "lido00228", _LIDO + "eventType/publication"})
LIDO_ORIGIN_EVENT_TYPES: frozenset[str] = LIDO_CREATED | LIDO_ISSUED
LIDO_PHOTOGRAPHY = _LIDO + "lido01127"

# Draft 45 (tgdk-D24 Ereignis as event type): a record whose events are all "Unknown event" takes each event's type
# from the portal view field "Ereignis", by exact label_de match, in graph/mocho only.
LIDO_UNKNOWN_EVENT_TYPES: frozenset[str] = frozenset({_LIDO + "lido00003", _LIDO + "eventType/unspecified_event"})
VIEW_FIELD_EREIGNIS = "flex_mus_neu_100"
EVENT_TYPE_VIEW_KEYS = ("records_all_unknown", "records_paired", "pairing_skipped_more", "pairing_skipped_fewer",
                        "pairing_skipped_none", "events_from_view", "events_no_exact_match", "order_risk_records")
SCHEMA_URL      = "https://schema.org/url"
# Wikidata P791 "ISIL", direct claim (cls-D25 amendment 2026-12-15: replaces dbo:isil, whose domain dbo:Library
# would type museum and archive providers as libraries)
WDT_ISIL        = "http://www.wikidata.org/prop/direct/P791"
# Provider ISILs arrive as ZDB organisation IRIs (Decision 27; provider_isil_forms_20261213.csv: 498 of 498)
ZDB_ORG_BASE    = "http://ld.zdb-services.de/resource/organisations/"
MOCHO_AGENT     = MOCHO_NS + "Agent"
RICO_HAS_RST    = "https://www.ica.org/standards/RiC/ontology#hasRecordSetType"

PROV_ENTITY     = "http://www.w3.org/ns/prov#Entity"
PROV_AGENT      = "http://www.w3.org/ns/prov#Agent"
PROV_SW_AGENT   = "http://www.w3.org/ns/prov#SoftwareAgent"
PROV_DERIVED    = "http://www.w3.org/ns/prov#wasDerivedFrom"
PROV_ATTRIBUTED = "http://www.w3.org/ns/prov#wasAttributedTo"
PROV_GEN_TIME   = "http://www.w3.org/ns/prov#generatedAtTime"
PROV_ON_BEHALF  = "http://www.w3.org/ns/prov#actedOnBehalfOf"
DCAT_DATASET    = "http://www.w3.org/ns/dcat#Dataset"
DCTERMS_ID      = "http://purl.org/dc/terms/identifier"
DCTERMS_TYPE    = "http://purl.org/dc/terms/type"
DCTERMS_HAS_VER = "http://purl.org/dc/terms/hasVersion"
DCTERMS_REF     = "http://purl.org/dc/terms/references"
DCTERMS_RIGHTS  = "http://purl.org/dc/terms/rights"
DC_ID           = "http://purl.org/dc/elements/1.1/identifier"
DC_TITLE        = "http://purl.org/dc/elements/1.1/title"
DC_DESCRIPTION  = "http://purl.org/dc/elements/1.1/description"
# draft 39 (D19 items 1–4 and amendment): edm-set, XSLT version, source-record schema, graph-level subject
OWL_VERSION_INFO    = "http://www.w3.org/2002/07/owl#versionInfo"
DCTERMS_IS_PART_OF  = "http://purl.org/dc/terms/isPartOf"
DCTERMS_CONFORMS_TO = "http://purl.org/dc/terms/conformsTo"
GND_KULTURERBE      = "https://d-nb.info/gnd/4033560-4"
PROV_GRAPH_LEVEL_KEY = "urn:gemea:prov:graph-level"
# prov stats counters of emit_prov_triples that reach the run stats (rule 6 IRI checks, rule 8 multi counters)
PROV_COUNTER_KEYS: tuple[str, ...] = (
    "prov_iri_skipped_href", "prov_iri_skipped_provider_uri", "prov_iri_skipped_rights",
    "prov_iri_skipped_local_pathname", "prov_source_multi_dataset", "prov_dataset_multi_type",
)

DCTERMS_CREATOR = "http://purl.org/dc/terms/creator"
DCTERMS_CONTRIBUTOR = "http://purl.org/dc/terms/contributor"
DCTERMS_PUBLISHER   = "http://purl.org/dc/terms/publisher"
# In graph/mocho the DC agent elements carry literals only (MOCHO v2.0
# types them owl:DatatypeProperty, cls-D59); an agent IRI goes on the DCT counterpart instead.
DC_AGENT_IRI_TARGET: dict[str, str] = {
    "http://purl.org/dc/elements/1.1/creator":     DCTERMS_CREATOR,
    "http://purl.org/dc/elements/1.1/contributor": DCTERMS_CONTRIBUTOR,
    "http://purl.org/dc/elements/1.1/publisher":   DCTERMS_PUBLISHER,
}
DC_CONTRIBUTOR  = "http://purl.org/dc/elements/1.1/contributor"
DC_SUBJECT      = "http://purl.org/dc/elements/1.1/subject"
DCTERMS_SUBJECT = "http://purl.org/dc/terms/subject"
XSD_DATETIME    = "http://www.w3.org/2001/XMLSchema#dateTime"
XSD_FLOAT       = "http://www.w3.org/2001/XMLSchema#float"
XSD_ANYURI      = "http://www.w3.org/2001/XMLSchema#anyURI"

# ─── Property skip sets ───────────────────────────────────────────────────────

SUBJECT_KEYS = frozenset({"dcSubject", "dcTermsSubject"})

_MOCHO_SKIP = frozenset({
    "about", "hierarchyType",
    "creator", "contributor",
    "dcSubject", "dcTermsSubject",
    "dcType",
    "edmType",         # edm:type literal ("IMAGE" etc.); replaced by mocho:mediaType vocnet IRI
    "aggregationEntity", "hierarchyPosition",
    "hasMet",          # edm:hasMet is an EDM Event property; no mocho alignment, skip in mocho graph
    "hasType",         # handled by emit_hastype_triples(); IRI-with-label-stub (D16/D17)
    "currentLocation", # handled by emit_current_location_triples(); IRI-with-label-stub (D16/D17)
})

# ─── Prefix expansion table ───────────────────────────────────────────────────

_PREFIXES = {
    "rdam":    "http://rdaregistry.info/Elements/m/",
    "rdaw":    "http://rdaregistry.info/Elements/w/",
    "rdae":    "http://rdaregistry.info/Elements/e/",
    "rdac":    "http://rdaregistry.info/Elements/c/",
    "rdact":   "http://rdaregistry.info/termList/RDACarrierType/",
    "dc":      "http://purl.org/dc/elements/1.1/",
    "dcterms": "http://purl.org/dc/terms/",
    "rico":    "https://www.ica.org/standards/RiC/ontology#",
    "ric-rst": "https://www.ica.org/standards/RiC/vocabularies/recordSetTypes#",
    "skos":    "http://www.w3.org/2004/02/skos/core#",
    "owl":     "http://www.w3.org/2002/07/owl#",
    "rdfs":    "http://www.w3.org/2000/01/rdf-schema#",
    "foaf":    "http://xmlns.com/foaf/0.1/",
    "edm":     EDM_NS,
    "mo":      "http://purl.org/ontology/mo/",
    "aco":     "https://w3id.org/ac-ontology/aco#",
    "ec":      "http://www.ebu.ch/metadata/ontologies/ebucoreplus#",
    "mocho":   MOCHO_NS,
    "gndo":    GNDO_NS,
    "ddb":         "http://www.deutsche-digitale-bibliothek.de/",
    "ddbedm":      DDBEDM_NS,
    "vocnet-htype": _HTYPE_PREFIX,
    "ore":         "http://www.openarchives.org/ore/terms/",
    "wgs84_pos":   WGS84_NS,
}

# ─── EDM entity type map ──────────────────────────────────────────────────────

_EDM_ENTITY_TYPES = {
    "ProvidedCHO":  EDM_NS + "ProvidedCHO",
    "Agent":        EDM_NS + "Agent",
    "Place":        EDM_NS + "Place",
    "TimeSpan":     EDM_NS + "TimeSpan",
    "WebResource":  EDM_NS + "WebResource",
    "Aggregation":  "http://www.openarchives.org/ore/terms/Aggregation",
    "Concept":      "http://www.w3.org/2004/02/skos/core#Concept",
    "PhysicalThing": EDM_NS + "PhysicalThing",
    "Event":        EDM_NS + "Event",
}

# ─── Namespace tuple (used for mocho_vocab properties_new tracking) ─────────

_NEW_NS: tuple[str, ...] = (
    "http://rdaregistry.info/Elements/",
    "https://www.ica.org/standards/RiC/",
    MOCHO_NS,
    "http://purl.org/ontology/mo/",
    "https://w3id.org/ac-ontology/",
    "http://www.ebu.ch/metadata/ontologies/ebucoreplus#",
)

# ─── W-slot classes (werk_staging trigger until D30; staging now follows werk_groups.py / werklink-D29) ──

_W_SLOT_CLASSES: frozenset[str] = frozenset({
    "http://rdaregistry.info/Elements/c/C10001",  # rdac:C10001 Work
    "http://purl.org/ontology/mo/MusicalWork",    # mo:MusicalWork
})

# ─── Primary WEMI level per class ─────────────────────────────────────────────

_CLASS_WEMI: dict[str, str] = {
    # W — Work
    "http://rdaregistry.info/Elements/c/C10001":                       "W",
    "http://purl.org/ontology/mo/MusicalWork":                         "W",
    "http://www.ebu.ch/metadata/ontologies/ebucoreplus#EditorialWork":  "W",
    # M — Manifestation
    "http://rdaregistry.info/Elements/c/C10007":                       "M",
    MOCHO_NS + "Manifestation":                                        "M",
    "https://w3id.org/ac-ontology/aco#AudioManifestation":             "M",
    "http://purl.org/ontology/mo/MusicalManifestation":                "M",
    "http://www.ebu.ch/metadata/ontologies/ebucoreplus#MediaResource":  "M",
    # RiC — no WEMI slot
    "https://www.ica.org/standards/RiC/ontology#RecordSet":  "",
    "https://www.ica.org/standards/RiC/ontology#Record":     "",
    "https://www.ica.org/standards/RiC/ontology#RecordPart": "",
    "https://www.ica.org/standards/RiC/ontology#RecordResource": "",
}

# ─── Contributor column selection: (wemi, target_class) → lido_event_types col ─

_CONTRIBUTOR_COL: dict[tuple[str, str], str] = {
    ("M", "http://rdaregistry.info/Elements/c/C10007"):        "rdam_agent_prop",
    ("M", MOCHO_NS + "Manifestation"):                         "rdam_agent_prop",
    ("W", "http://rdaregistry.info/Elements/c/C10001"):        "rdaw_agent_prop",
    ("W", MOCHO_NS + "Work"):                                  "rdaw_agent_prop",  # cls-D02 amendment; Work nodes of draft 40
    ("",  "https://www.ica.org/standards/RiC/ontology#RecordSet"):  "rico_agent_prop",
    ("",  "https://www.ica.org/standards/RiC/ontology#Record"):     "rico_agent_prop",
    ("",  "https://www.ica.org/standards/RiC/ontology#RecordPart"): "rico_agent_prop",
    ("",  "https://www.ica.org/standards/RiC/ontology#RecordResource"): "rico_agent_prop",
}

# ─── Event place column selection: (wemi, target_class) → lido_event_types col ─
# cls-D02 amendment: a Work-level record takes the event place from the RDA Work column; Manifestation-level
# records keep dcterms:spatial as today (rdam_place_prop is not read, sprint-01 draft 27).

_PLACE_COL: dict[tuple[str, str], str] = {
    ("W", "http://rdaregistry.info/Elements/c/C10001"):        "rdaw_place_prop",
    ("W", MOCHO_NS + "Work"):                                  "rdaw_place_prop",
}

# ─── JSON key → predicate IRI (ddbedm passthrough and mocho alignment lookup) ─

_DDBEDM_PROP: dict[str, str] = {
    # DC elements 1.1
    "title":               "http://purl.org/dc/elements/1.1/title",
    "creator":             "http://purl.org/dc/elements/1.1/creator",
    "contributor":         "http://purl.org/dc/elements/1.1/contributor",
    "date":                "http://purl.org/dc/elements/1.1/date",
    "description":         "http://purl.org/dc/elements/1.1/description",
    "format":              "http://purl.org/dc/elements/1.1/format",
    "identifier":          "http://purl.org/dc/elements/1.1/identifier",
    "language":            "http://purl.org/dc/elements/1.1/language",
    "publisher":           "http://purl.org/dc/elements/1.1/publisher",
    "dcPublisher":         "http://purl.org/dc/elements/1.1/publisher",  # the cortex key (#21); now in graph/mocho too
    "relation":            "http://purl.org/dc/elements/1.1/relation",
    "rights":              "http://purl.org/dc/elements/1.1/rights",
    "source":              "http://purl.org/dc/elements/1.1/source",
    "coverage":            "http://purl.org/dc/elements/1.1/coverage",
    "dcSubject":           "http://purl.org/dc/elements/1.1/subject",
    "dcType":              "http://purl.org/dc/elements/1.1/type",
    # DC terms
    "alternative":         "http://purl.org/dc/terms/alternative",
    "dcTermsSubject":      "http://purl.org/dc/terms/subject",
    "dcTermsLanguage":     "http://purl.org/dc/terms/language",
    "isPartOf":            "http://purl.org/dc/terms/isPartOf",
    "issued":              "http://purl.org/dc/terms/issued",
    "extent":              "http://purl.org/dc/terms/extent",
    "medium":              "http://purl.org/dc/terms/medium",
    "tableOfContents":     "http://purl.org/dc/terms/tableOfContents",
    "hasPart":             "http://purl.org/dc/terms/hasPart",
    "spatial":             "http://purl.org/dc/terms/spatial",
    "dcTermsRights":       "http://purl.org/dc/terms/rights",
    # EDM
    "currentLocation":     EDM_NS + "currentLocation",
    "hasMet":              EDM_NS + "hasMet",
    "hasType":             EDM_NS + "hasType",
    "isNextInSequence":    EDM_NS + "isNextInSequence",
    "isShownAt":           EDM_NS + "isShownAt",
    "isShownBy":           EDM_NS + "isShownBy",
    "wasPresentAt":        EDM_NS + "wasPresentAt",
    "isRelatedTo":         EDM_NS + "isRelatedTo",
    "edmType":             EDM_NS + "type",
    "object":              EDM_NS + "object",
    "aggregatedCHO":       EDM_NS + "aggregatedCHO",
    "aggregator":          EDM_NS + "aggregator",
    "dataProvider":        EDM_NS + "dataProvider",
    "edmRights":           EDM_NS + "rights",
    "provider":            EDM_NS + "provider",
    "hasView":             EDM_NS + "hasView",
    "begin":               EDM_NS + "begin",
    "end":                 EDM_NS + "end",
    "occurredAt":          EDM_NS + "occurredAt",
    "occuredAt":           EDM_NS + "occurredAt",  # typo variant in corpus
    "happenedAt":          EDM_NS + "happenedAt",
    # WGS84 Basic Geo (edm:Place coordinates; typed by _DDBEDM_TYPED_LITERAL)
    "lat":                 WGS84_NS + "lat",
    "long":                WGS84_NS + "long",
    "alt":                 WGS84_NS + "alt",
    # SKOS
    "prefLabel":           "http://www.w3.org/2004/02/skos/core#prefLabel",
    "altLabel":            "http://www.w3.org/2004/02/skos/core#altLabel",
    "note":                "http://www.w3.org/2004/02/skos/core#note",
    "notation":            "http://www.w3.org/2004/02/skos/core#notation",
    # RDF / OWL
    "type":                "http://www.w3.org/1999/02/22-rdf-syntax-ns#type",
    "sameAs":              "http://www.w3.org/2002/07/owl#sameAs",
    # FOAF
    "name":                "http://xmlns.com/foaf/0.1/name",
    # GND
    "biographicalInformation": GNDO_NS + "biographicalInformation",
    "dateOfBirth":             GNDO_NS + "dateOfBirth",
    "dateOfDeath":             GNDO_NS + "dateOfDeath",
    "dateOfEstablishment":     GNDO_NS + "dateOfEstablishment",
    "dateOfTermination":       GNDO_NS + "dateOfTermination",
    "gender":                  GNDO_NS + "gender",
    "placeOfBirth":            GNDO_NS + "placeOfBirth",
    "placeOfDeath":            GNDO_NS + "placeOfDeath",
    "professionOrOccupation":  GNDO_NS + "professionOrOccupation",
    # CIDOC-CRM (LIDO events)
    "P11_had_participant": CIDOC_NS + "P11_had_participant",
    # DDB-internal structural fields (preserved in ddbedm, skipped in mocho)
    "hierarchyType":      DDBEDM_NS + "hierarchyType",
    "hierarchyPosition":  DDBEDM_NS + "hierarchyPosition",   # draft 01 (#5): DDB-EDM namespace, as hierarchyType
    "aggregationEntity":  DDBEDM_NS + "aggregationEntity",
}

# ─── ddbedm-only JSON key → predicate IRI (gemea #14) ─────────────────────────
# Read only by emit_ddbedm_triples, so graph/mocho does not change. Keys in neither
# map fall back to DDBEDM_NS + key and are counted as ddbedm_unmapped_keys.

_DDBEDM_EXTRA_PROP: dict[str, str] = {
    "created":     "http://purl.org/dc/terms/created",
    "temporal":    "http://purl.org/dc/terms/temporal",
}

# Keys the ddbedm passthrough never emits: dcTermSubject is a typo copy of dcTermsSubject
# (props-mapping ADR Decision 18); values it holds beyond dcTermsSubject are counted.
_DDBEDM_SKIP: frozenset[str] = frozenset({"about", "dcTermSubject"})

# ─── (entity type, JSON key) → literal datatype for the ddbedm passthrough ────
# Values of these keys go through utils.coord_to_nt_obj instead of value_to_nt_obj:
# the source delivers JSON numbers or numeric strings, which EDM types as float.

_DDBEDM_TYPED_LITERAL: dict[tuple[str, str], str] = {
    ("Place", "lat"):  XSD_FLOAT,
    ("Place", "long"): XSD_FLOAT,
    ("Place", "alt"):  XSD_FLOAT,
}

# Absolute bounds of a WGS84 coordinate; values beyond are emitted as delivered and counted.
_COORD_LIMIT: dict[str, float] = {"lat": 90.0, "long": 180.0}

# ─── Archival containment (tgdk-D11 decision 5; gemea #17) ────────────────────
# Between two archival levels the child is rico:isDirectlyIncludedIn its parent; any other
# parent link stays dcterms:isPartOf. htype_038–041 are not levels here (scope open in #17).

ARCHIVAL_HTYPES: frozenset[str] = frozenset(
    {f"htype_0{n}" for n in range(30, 38)} | {"htype_048"}
)
RICO_IS_DIRECTLY_INCLUDED_IN = "https://www.ica.org/standards/RiC/ontology#isDirectlyIncludedIn"
