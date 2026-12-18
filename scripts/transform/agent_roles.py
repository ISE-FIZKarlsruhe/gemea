"""Agent roles from bracket parts of creator and contributor names (sprint-01 draft 15 `agent roles`, gemea #19).

Spec: sprint-01 draft 15 (`cls-D68 agent role links`). A value "Name (Activity) (Role)" gives the
role rows of config/transform/lookup_agent_role.csv whose role_string equals one of its bracket parts; the row's
RDA member (as its object variant) or its MOCHO hub becomes the property of the link from the record to the agent.

Pure functions, no I/O except load_role_lookup. The record-level choices (Zeichner map signal, Stifter event
tiebreak) are made here from the record; the WEMI slot of the record is applied by role_predicate at emission.
"""

from __future__ import annotations

import csv
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .constants import MOCHO_NS

ROLE_KEY = "_role"
ROLE_COLUMNS = ("role_string", "kind", "option", "condition", "rda_member", "level", "hub_fallback",
                "mocho_version", "tiebreak_by_event_type")
LEVELS = ("Work", "Expression", "Manifestation", "Item", "")
_LEVEL_SLOT = {"Work": "W", "Manifestation": "M"}
_OBJECT_BASE = {
    "rdaw": "http://rdaregistry.info/Elements/w/object/",
    "rdae": "http://rdaregistry.info/Elements/e/object/",
    "rdam": "http://rdaregistry.info/Elements/m/object/",
    "rdai": "http://rdaregistry.info/Elements/i/object/",
}
# The RDA members whose object variants mocho-draft.ttl declares (cls-D33, cls-D57); the code writes only these.
OBJECT_VARIANT_MEMBERS = frozenset({
    "rdaw:P10046", "rdaw:P10048", "rdaw:P10051", "rdaw:P10052", "rdaw:P10056", "rdaw:P10058", "rdaw:P10061",
    "rdaw:P10062", "rdaw:P10065", "rdaw:P10069", "rdaw:P10202", "rdaw:P10287", "rdae:P20330",
    "rdam:P30070", "rdam:P30078", "rdam:P30081", "rdam:P30082", "rdam:P30083", "rdai:P40019", "rdai:P40021",
})
# Hub of a member whose lookup row has no hub_fallback: the hub its object variant sits under in mocho-draft.ttl.
HUB_OF_MEMBER = {
    "rdam:P30083": "mocho:hasPublisher",
    "rdam:P30070": "mocho:hasContributor",
    "rdam:P30078": "mocho:hasContributor",
    "rdam:P30081": "mocho:hasContributor",
    "rdam:P30082": "mocho:hasContributor",
}
ROLE_OUTCOMES = ("role_linked", "role_unlinked", "role_on_hold", "role_deferred", "literal_kept",
                 "role_part_unmatched")

_PART_RE = re.compile(r"\(([^()]*)\)")
_DATE_RE = re.compile(r"^(ca\.?\s*)?[0-9][0-9 ?./\-–]*$")
_WORD_RE = re.compile(r"[a-zäöüß]+")
# Ported verbatim from queries/sql/analysis/agent_role_zeichner_map_signal.sql (l.44–53); a parity test reads it back.
MAP_EXCLUDED_CARDS = (
    "(post|ansichts|ansicht|kartei|eintritts|eintrits|einlass|archiv|spiel|visiten|speise|speisen|menü|getränke|wein|"
    "essen|glückwunsch|gruß|tisch|fahr|mitglieds|mitglied|einladungs|lebensmittel|brot|zucker|kleider|muster|motiv|"
    "werbe|reklame|brief|trauer|beileids|kondolenz|dank|dankes|danksagungs|kenn|ausweis|identitäts|legitimations|"
    "steuer|lohnsteuer|kontroll|zahl|zähl|telefon|ehren|nummern|geschäfts|firmen|registrier|gewinnspiel|"
    "gewinnspielteilnahme|delegierten|bestell|tanz|klapp|besitzstands|spenden|beitrags|verlobungs|hochzeits|"
    "geburtstags|gedenk|erinnerungs|schmuck|fahndungs|platz|arbeits|bord|spruch|sammel|autogramm|knopf|antwort|"
    "personal|bezugs|wahl|geld|kredit|loch|programm|seifen|bewerber|begleit|lager|stempel|quartier|empfehlungs|"
    "termin|kur|porträt|paket|geschenk|stimm|park|vordruck|konfirmations|kommunion|jugendherbergs|berechtigungs|"
    "quittungs|teilnehmer|melde|versicherungs|kabinett|vertreter|avis|drucksachen|kunstdruck|druckgrafik|"
    "weihnachts|neujahrs|neujahr|oster|jubiläums|speicher|bastel|abonnement|abonnenten|konzert|tribüne|wahrsage|"
    "haushalts|verpflegungs|wohnungs|ereignis|textil|tuch|farb|farben|foto|bild|künstler|schlaf|kuss|hut|namenstag|"
    "silberhochzeits|goldhochzeits|anmeldungs|benachrichtigungs|wahlbenachrichtigungs|mitteilungs|bestätigungs|"
    "betreuungs|abrechnungs|erkennungs|pass|trenn|unfallschutz|handwerks|handwerk|wäscheknopf|blech|aufstell|"
    "aufklapp|stab|spar|streik|kandidaten|nachweis|wettbewerbs|zieh|ehrenmitglieds|gelegenheits|andenken|"
    "kindergeburtstags|lebenszeichen|hochzeitsmenü|kriegsgefangenen|verwundeten|arbeitslosen|wehrstamm|einreihungs|"
    "reichskleider|drahtfunkmelde|zeitfahr|zugfahr|beifalls|agitations|fest|tagungs|potpourri|kartoffel|koch|rechen|"
    "wortbild|ausstellungsfalt|werbefalt|musterfalt|gewichte|camping|fahrrad|tourismus|riesen|web|druck|unfallschutz)"
    "karten?$"
)
_MAP_EXCLUDED_RE = re.compile(MAP_EXCLUDED_CARDS)
_MAP_RES = (re.compile(r"^karten(werke?|skizze|entwurf)$"), re.compile(r"^(kartogra|kartograf|cartogra|kartier)"),
            re.compile(r"(atlas|atlanten|globus|globen|stadtplan|stadtpläne)$"))
_STIFTER_EVENT_OPTION = {"http://terminology.lido-schema.org/lido00226": 1,   # Commissioning
                         "http://terminology.lido-schema.org/lido00001": 2}   # Change of legal title


@dataclass(frozen=True)
class RoleRow:
    """One row of lookup_agent_role.csv."""

    role_string: str
    kind: str
    option: int
    condition: str
    rda_member: str
    level: str
    hub_fallback: str
    mocho_version: str
    tiebreak: bool

    @property
    def is_role(self) -> bool:
        """A role part (A2): kind role, or an activity with an RDA member."""
        return self.kind == "role" or (self.kind == "activity" and bool(self.rda_member))


RoleLookup = dict[str, list[RoleRow]]   # role_string → its rows, by option


def load_role_lookup(path: Path) -> RoleLookup:
    """Read lookup_agent_role.csv. Raises ValueError naming the row for a missing column, an unknown level, a
    member without an object variant, or a member whose hub is unknown."""
    lookup: RoleLookup = {}
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in ROLE_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"column(s) {', '.join(missing)} missing")
        for line_no, raw in enumerate(reader, start=2):
            row = {k: (raw.get(k) or "").strip() for k in ROLE_COLUMNS}
            where = f"row {line_no} ({row['role_string']!r})"
            if row["level"] not in LEVELS:
                raise ValueError(f"{where}: unknown level {row['level']!r}")
            member = row["rda_member"]
            if member and member not in OBJECT_VARIANT_MEMBERS:
                raise ValueError(f"{where}: {member} has no object variant in MOCHO")
            if member and not row["hub_fallback"] and member not in HUB_OF_MEMBER:
                raise ValueError(f"{where}: no hub_fallback and no known hub for {member}")
            lookup.setdefault(row["role_string"], []).append(RoleRow(
                role_string=row["role_string"], kind=row["kind"], option=int(row["option"] or 1),
                condition=row["condition"], rda_member=member, level=row["level"],
                hub_fallback=row["hub_fallback"], mocho_version=row["mocho_version"],
                tiebreak=row["tiebreak_by_event_type"] == "yes",
            ))
    for rows in lookup.values():
        rows.sort(key=lambda r: r.option)
    return lookup


def _expand(curie: str) -> str:
    if curie.startswith("mocho:"):
        return MOCHO_NS + curie[len("mocho:"):]
    prefix, _, local = curie.partition(":")
    return _OBJECT_BASE[prefix] + local


def role_predicate(row: RoleRow, wemi: str) -> tuple[str, str]:
    """(predicate IRI, source) of a role row on a record of WEMI slot wemi (B; Decision 26, G3).

    The object variant when the row's level is the record's slot (Work on W, Manifestation on M), else the hub:
    the row's hub_fallback, or the hub of its member. source = role_string (object variant) or hub_fallback.
    """
    if row.rda_member and _LEVEL_SLOT.get(row.level) == wemi and wemi:
        return _expand(row.rda_member), "role_string"
    hub = row.hub_fallback or HUB_OF_MEMBER.get(row.rda_member, "mocho:hasContributor")
    return _expand(hub), "hub_fallback"


def is_date_part(part: str) -> bool:
    """A1: a bracket part that is a date ("1799", "Ca. 1800", "1800-1880")."""
    return bool(_DATE_RE.match(part.lower()))


def is_map_word(word: str) -> bool:
    """A map word of a lower-cased dc:type word (the SQL's rule, verbatim)."""
    if re.search(r"karten?$", word) and not _MAP_EXCLUDED_RE.search(word):
        return True
    return any(p.search(word) for p in _MAP_RES)


def map_signal(htype: str, dc_types: list[str]) -> bool:
    """Zeichner option 1: htype_019 (Map) or a map word in dc:type."""
    if "htype_019" in htype.split():
        return True
    return any(is_map_word(w) for t in dc_types for w in _WORD_RE.findall(t.lower()))


def parse_role_parts(
    name: str, lookup: RoleLookup, has_map_signal: bool = False, stifter_option: int | None = None,
) -> dict:
    """A1–A5 for one value: the role rows that give a predicate, and the facts the emitters and stats need.

    Returns {"rows": [(RoleRow, source)], "has_role_part", "on_hold", "deferred", "unmatched", "keep_literal"}.
    source = role_string or event_type_tiebreak (Stifter decided by an event). keep_literal (G1 (b)): any non-date
    part gives no role (unmatched, an activity without a member, on hold, deferred).
    """
    parts = [p.strip() for p in _PART_RE.findall(name)]
    parts = [p for p in parts if p and not is_date_part(p)]
    has_digitalisierung = "Digitalisierung" in parts
    rows: list[tuple[RoleRow, str]] = []
    facts = {"has_role_part": False, "on_hold": False, "deferred": False, "unmatched": False}
    keep_literal = False
    for part in parts:
        options = lookup.get(part)
        if not options:
            facts["unmatched"] = True
            keep_literal = True
            continue
        if not any(r.is_role for r in options):
            continue   # an activity without a member: matched, so no literal, but no role (A2, C)
        facts["has_role_part"] = True
        row, source = options[0], "role_string"
        if part == "Zeichner":
            row = options[0] if has_map_signal else options[-1]
        elif options[0].tiebreak and stifter_option is not None:
            row = next((r for r in options if r.option == stifter_option), options[0])
            source = "event_type_tiebreak"
        if row.mocho_version == "hold":
            facts["on_hold"] = True
            keep_literal = True
            continue
        if part == "Digitalisierung":
            facts["deferred"] = True
            keep_literal = True
            continue
        if part == "Aufnahme" and has_digitalisierung:
            continue
        rows.append((row, source))
    return {"rows": rows, "keep_literal": keep_literal, **facts}


def stifter_option(event_types: set[str]) -> int | None:
    """Stifter rule 8: lido00226 Commissioning → option 1, lido00001 Change of legal title → option 2; else None."""
    for lido, option in sorted(_STIFTER_EVENT_OPTION.items(), key=lambda kv: kv[1]):
        if lido in event_types:
            return option
    return None


_P0_KEPT = ("http://purl.org/dc/terms/", "https://www.ica.org/standards/RiC/ontology#")


def p0_is_replaced(pred: str) -> bool:
    """cls-D68 decision 1: a dcterms: or rico: link stays next to the role; any other (class-specific) one yields."""
    return not pred.startswith(_P0_KEPT)


def role_preds(role: dict | None, wemi: str) -> list[tuple[str, str]]:
    """Distinct (predicate, source) of a value's role rows and of the rows merged into it, first source wins."""
    if not role:
        return []
    out: dict[str, str] = {}
    for result in [role, *role.get("merged", [])]:
        for row, source in result["rows"]:
            pred, how = role_predicate(row, wemi)
            out.setdefault(pred, "event_type_tiebreak" if source == "event_type_tiebreak" else how)
    return list(out.items())


@dataclass
class RoleCtx:
    """The record's facts for role emission and the per-record role counters (draft 15 §D)."""

    wemi: str
    sector: str
    target_class: str
    lines: set[tuple[str, str]] = field(default_factory=set)   # (predicate, canonical IRI) written in this record
    dispatch: Counter[tuple[str, str, str, str, bool]] = field(default_factory=Counter)   # → value × predicate
    values: Counter[tuple[str, str]] = field(default_factory=Counter)   # (sector, outcome) → values

    def count_value(self, role: dict, linked: bool, literal_written: bool) -> None:
        """Value outcomes of one value and of every value merged into it (each counts as a value)."""
        for result in [role, *role.get("merged", [])]:
            if result["rows"]:
                outcome = "role_linked" if linked else "role_unlinked"
            elif result["on_hold"]:
                outcome = "role_on_hold"
            elif result["deferred"] or result["has_role_part"]:
                outcome = "role_deferred"
            else:
                outcome = ""
            if outcome:
                self.values[(self.sector, outcome)] += 1
            if result["unmatched"]:
                self.values[(self.sector, "role_part_unmatched")] += 1
        if literal_written:
            self.values[(self.sector, "literal_kept")] += 1

    def count_pairs(self, preds: list[tuple[str, str]], conflict: bool) -> None:
        for pred, source in preds:
            self.dispatch[(self.sector, self.target_class, source, pred, conflict)] += 1


DISPATCH_CSV_COLUMNS = ("sector", "target_class", "source", "predicate", "role_wins_conflict",
                        "n_pairs", "n_values", "n_records")
VALUES_CSV_COLUMNS = ("sector", "outcome", "n_values")


def add_record_roles(totals: dict, record_roles: dict) -> None:
    """Add one record's {"dispatch", "values"} Counters to the run totals; n_records counts each key once."""
    totals["dispatch"].update(record_roles.get("dispatch", {}))
    totals["records"].update(set(record_roles.get("dispatch", {})))
    totals["values"].update(record_roles.get("values", {}))


def write_role_csvs(totals: dict, dispatch_path: Path, values_path: Path) -> None:
    """The two draft 15 §D stats files, rows sorted. n_values = n_pairs: a value counts each predicate once."""
    with open(dispatch_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(DISPATCH_CSV_COLUMNS)
        for key in sorted(totals["dispatch"], key=lambda k: tuple(map(str, k))):
            sector, cls, source, pred, conflict = key
            n = totals["dispatch"][key]
            w.writerow([sector, cls, source, pred, str(conflict).lower(), n, n, totals["records"][key]])
    with open(values_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(VALUES_CSV_COLUMNS)
        for (sector, outcome), n in sorted(totals["values"].items()):
            w.writerow([sector, outcome, n])


def role_stats_block(totals: dict, lookup_path: str | None) -> dict:
    """The stats JSON block: the lookup read, value outcomes and value × predicate pairs per source."""
    outcomes = {o: 0 for o in ROLE_OUTCOMES}
    for (_, outcome), n in totals["values"].items():
        outcomes[outcome] = outcomes.get(outcome, 0) + n
    by_source: dict[str, int] = {}
    conflicts = 0
    for (_, _, source, _, conflict), n in totals["dispatch"].items():
        by_source[source] = by_source.get(source, 0) + n
        conflicts += n if conflict else 0
    return {"lookup": lookup_path, "values": outcomes, "pairs_by_source": dict(sorted(by_source.items())),
            "pairs_role_wins_conflict": conflicts}


def merge_role_blocks(blocks: list) -> dict | None:
    """Sum the agent_roles stats blocks of several shards (merge.py, tools/merge_stats.py); None if all are None."""
    present = [b for b in blocks if b]
    if not present:
        return None
    out: dict = {"lookup": present[0].get("lookup"), "values": {}, "pairs_by_source": {},
                 "pairs_role_wins_conflict": 0}
    for b in present:
        for part in ("values", "pairs_by_source"):
            for k, v in b.get(part, {}).items():
                out[part][k] = out[part].get(k, 0) + v
        out["pairs_role_wins_conflict"] += b.get("pairs_role_wins_conflict", 0)
    out["pairs_by_source"] = dict(sorted(out["pairs_by_source"].items()))
    return out


def merge_role_csv(paths: list[Path], out: Path) -> int:
    """Sum shard CSVs of one kind (dispatch or values) by their key columns; returns the rows written."""
    totals: dict[tuple, list[int]] = {}
    header: list[str] = []
    for path in paths:
        with open(path, encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            header = next(reader)
            n_keys = len([c for c in header if not c.startswith("n_")])
            for row in reader:
                key, counts = tuple(row[:n_keys]), [int(x) for x in row[n_keys:]]
                old = totals.setdefault(key, [0] * len(counts))
                totals[key] = [a + b for a, b in zip(old, counts)]
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        for key in sorted(totals):
            w.writerow([*key, *totals[key]])
    return len(totals)
