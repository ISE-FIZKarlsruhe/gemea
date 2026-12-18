"""Tests for linking.py and ner.py."""

from __future__ import annotations

from pathlib import Path

import linking
import ner
import pytest
import run_files
import run_folder as rf
from nquads import GRAPH_WORK


@pytest.fixture()
def facts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> run_files.RunFacts:
    monkeypatch.setattr(run_files, "min_term_length", lambda repo, commit: 3)
    return run_files.load_run(rf.make_run(tmp_path), tmp_path)[0]


@pytest.mark.parametrize(
    "source, expected",
    [("isbd_title", "rule-span"), ("isbd_other_title", "rule-span"), ("volume_rule", "rule-span"), ("flair", "model-span")],
)
def test_path_of_known_source(source: str, expected: str) -> None:
    assert linking.path_of(source) == expected


@pytest.mark.parametrize("source", ["", "ocr", "Flair"])
def test_path_of_unknown_source_raises(source: str) -> None:
    with pytest.raises(linking.RowError):
        linking.path_of(source)


def test_data_quads_counts_per_path_and_distinct() -> None:
    counts = linking.GraphCounts()

    quads = list(linking.data_quads(rf.LINKS, rf.RUN_ID, counts))

    assert counts.rows == {"rule-span": 3, "model-span": 1}
    assert counts.triples == {"rule-span": rf.RULE_SPAN_TRIPLES, "model-span": rf.MODEL_SPAN_TRIPLES}
    assert counts.distinct == rf.DISTINCT_TRIPLES
    assert len(quads) == rf.RULE_SPAN_TRIPLES + rf.MODEL_SPAN_TRIPLES + rf.DISTINCT_TRIPLES
    assert len(set(quads)) == len(quads)


def test_data_quads_shared_work_is_in_both_path_graphs_and_once_in_graph_work() -> None:
    quads = list(linking.data_quads(rf.LINKS, rf.RUN_ID, linking.GraphCounts()))
    exact_match = "<http://www.w3.org/2004/02/skos/core#exactMatch>"

    graphs = [graph for (subject, predicate, _), graph in quads if predicate == exact_match and subject.endswith("/work/1>")]

    assert sorted(graphs) == sorted(
        [f"<{GRAPH_WORK}>", f"<{GRAPH_WORK}/{rf.RUN_ID}/rule-span>", f"<{GRAPH_WORK}/{rf.RUN_ID}/model-span>"]
    )


def test_data_quads_link_row_gives_mocho_object_and_work_iris() -> None:
    quads = list(linking.data_quads(rf.LINKS[:1], rf.RUN_ID, linking.GraphCounts()))
    links = [q for q in quads if q[0][1] == "<https://w3id.org/mocho#manifests>"]

    assert links == [
        (
            (
                f"<https://gemea.ise.fiz-karlsruhe.de/mocho/{rf.OBJ_A}>",
                "<https://w3id.org/mocho#manifests>",
                "<https://gemea.ise.fiz-karlsruhe.de/work/1>",
            ),
            graph,
        )
        for graph in (f"<{GRAPH_WORK}/{rf.RUN_ID}/rule-span>", f"<{GRAPH_WORK}>")
    ]
    assert not any("deutsche-digitale-bibliothek.de/item/" in q[0][0] for q in quads)


RDF_TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
MUSICAL_WORK = "<http://purl.org/ontology/mo/MusicalWork>"
RDA_WORK = "<http://rdaregistry.info/Elements/c/C10001>"
MOCHO_WORK = "<https://w3id.org/mocho#Work>"


def classes(quads: list[tuple[tuple[str, str, str], str]], work: str, graph: str) -> list[str]:
    return sorted(t[2] for t, g in quads if t[0] == work and t[1] == RDF_TYPE and g == graph)


def row(obj: str, group: str, gnd: str = "1", source: str = "isbd_title") -> dict[str, str]:
    return {"obj_id": obj * 32, "status": "linked", "gnd_uri": f"https://d-nb.info/gnd/{gnd}",
            "matched_span_source": source, "type_group": group}


def test_music_row_types_its_work_musical_work_not_rda_work() -> None:
    quads = list(linking.data_quads([row("A", "music")], rf.RUN_ID, linking.GraphCounts()))
    work = "<https://gemea.ise.fiz-karlsruhe.de/work/1>"

    assert classes(quads, work, f"<{GRAPH_WORK}>") == sorted([MOCHO_WORK, MUSICAL_WORK])


@pytest.mark.parametrize("group", ["libretto", "song", "manuscript", "multivolume", "work"])
def test_other_groups_type_their_work_rda_work(group: str) -> None:
    quads = list(linking.data_quads([row("A", group)], rf.RUN_ID, linking.GraphCounts()))
    work = "<https://gemea.ise.fiz-karlsruhe.de/work/1>"

    assert classes(quads, work, f"<{GRAPH_WORK}>") == sorted([MOCHO_WORK, RDA_WORK])


def test_work_from_music_and_libretto_rows_gets_both_classes_once() -> None:
    rows = [row("A", "music"), row("B", "libretto"), row("C", "song")]
    quads = list(linking.data_quads(rows, rf.RUN_ID, linking.GraphCounts()))
    work = "<https://gemea.ise.fiz-karlsruhe.de/work/1>"

    assert classes(quads, work, f"<{GRAPH_WORK}>") == sorted([MOCHO_WORK, MUSICAL_WORK, RDA_WORK])
    assert len(quads) == len(set(quads))


@pytest.mark.parametrize("group", ["", "not_linked", "opera"])
def test_row_with_empty_or_unknown_type_group_raises_with_line_number(group: str) -> None:
    rows = [rf.LINKS[0], {**rf.LINKS[1], "type_group": group}]

    with pytest.raises(linking.RowError, match="line 3"):
        list(linking.data_quads(rows, rf.RUN_ID, linking.GraphCounts()))


@pytest.mark.parametrize(
    "field, value",
    [("obj_id", "abc"), ("gnd_uri", "http://d-nb.info/gnd/1"), ("gnd_uri", ""), ("matched_span_source", "")],
)
def test_data_quads_malformed_row_raises_with_line_number(field: str, value: str) -> None:
    rows = [rf.LINKS[0], {**rf.LINKS[1], field: value}]

    with pytest.raises(linking.RowError, match="line 3"):
        list(linking.data_quads(rows, rf.RUN_ID, linking.GraphCounts()))


def test_parameter_value_types() -> None:
    assert linking.parameter_value("baseline") == '"baseline"'
    assert linking.parameter_value(500).endswith("#integer>")
    assert linking.parameter_value(0.85) == '"0.85"^^<http://www.w3.org/2001/XMLSchema#decimal>'


def test_ner_triples_missing_rule_sha256_drops_the_agent_everywhere(facts: run_files.RunFacts) -> None:
    without = run_files.RunFacts(**{**vars(facts), "rule_sha256": None})

    triples = ner.ner_triples(without)

    assert not any("t10_rule_baseline" in term for triple in triples for term in triple)
    assert len(triples) == len(ner.ner_triples(facts)) - 4  # two types, identifier, wasAssociatedWith


def test_ner_triples_other_model_revision_has_no_published_scores(facts: run_files.RunFacts) -> None:
    other = run_files.RunFacts(**{**vars(facts), "model_revision": "f" * 40})

    triples = ner.ner_triples(other)

    assert not any("publishedEvaluation" in predicate for _, predicate, _ in triples)
    assert any("modelVersion" in predicate for _, predicate, _ in triples)


def test_linking_triples_missing_setting_gives_no_value_but_keeps_the_parameter(facts: run_files.RunFacts) -> None:
    without = run_files.RunFacts(**{**vars(facts), "min_term_length": None})
    counts = linking.GraphCounts()
    list(linking.data_quads(rf.LINKS, rf.RUN_ID, counts))

    triples = linking.linking_triples(without, counts)

    assert not any("param-value:link_gnd_local" in s and "min-term-length" in s for s, _, _ in triples)
    assert any(s == "<urn:gemea:param:link_gnd_local:min-term-length>" for s, _, _ in triples)


# --- Playbills (cls-D70 playbill performance link) ---

AFFECTED = "<https://prov-cred.org/ns/affectedPredicate>"
DOCUMENTS = "<http://www.cidoc-crm.org/cidoc-crm/P70_documents>"
PERFORMED = "<http://iflastandards.info/ns/lrm/lrmoo/R80_performed>"
F31 = "<http://iflastandards.info/ns/lrm/lrmoo/F31_Performance>"
MANIFESTS = "<https://w3id.org/mocho#manifests>"


def test_playbill_row_documents_a_performance_of_the_work_and_does_not_manifest_it() -> None:
    playbill = {**row("P", "work"), "link_kind": "performance"}
    quads = list(linking.data_quads([playbill], rf.RUN_ID, linking.GraphCounts()))
    record = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "P" * 32 + ">"
    performance = "<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "P" * 32 + "/performance>"
    work = "<https://gemea.ise.fiz-karlsruhe.de/work/1>"
    for graph in (f"<{GRAPH_WORK}/{rf.RUN_ID}/rule-span>", f"<{GRAPH_WORK}>"):
        in_graph = {t for t, g in quads if g == graph}
        assert {(record, DOCUMENTS, performance), (performance, RDF_TYPE, F31), (performance, PERFORMED, work)} <= in_graph
        assert not any(t[1] == MANIFESTS for t in in_graph)
        assert (work, "<http://www.w3.org/2004/02/skos/core#exactMatch>", "<https://d-nb.info/gnd/1>") in in_graph


@pytest.mark.parametrize("kind", ["", "manifestation"])
def test_empty_or_manifestation_link_kind_gives_mocho_manifests(kind: str) -> None:
    quads = list(linking.data_quads([{**row("A", "work"), "link_kind": kind}], rf.RUN_ID, linking.GraphCounts()))

    assert any(t[1] == MANIFESTS for t, _ in quads)
    assert not any(t[1] in (DOCUMENTS, PERFORMED) for t, _ in quads)


def test_unknown_link_kind_raises_with_line_number() -> None:
    with pytest.raises(linking.RowError, match="line 2: link_kind 'event'"):
        list(linking.data_quads([{**row("A", "work"), "link_kind": "event"}], rf.RUN_ID, linking.GraphCounts()))


def test_playbill_counts_its_three_triples_and_its_kind() -> None:
    counts = linking.GraphCounts()
    list(linking.data_quads([{**row("P", "work"), "link_kind": "performance"}, row("A", "work", gnd="2")], rf.RUN_ID, counts))

    assert counts.kinds == {"performance": 1, "manifestation": 1}
    assert counts.rows == {"rule-span": 2}
    # playbill 3 + Work 1 (2 + class) + record 1 + Work 2 (2 + class)
    assert counts.distinct == 3 + 3 + 1 + 3


def test_affected_predicates_add_the_performance_ones_only_with_a_playbill_link(facts: run_files.RunFacts) -> None:
    without = linking.GraphCounts()
    list(linking.data_quads(rf.LINKS, rf.RUN_ID, without))
    with_playbill = linking.GraphCounts()
    list(linking.data_quads([*rf.LINKS, {**row("P", "work"), "link_kind": "performance"}], rf.RUN_ID, with_playbill))

    def affected(counts: linking.GraphCounts) -> set[str]:
        return {o for _, p, o in linking.linking_triples(facts, counts) if p == AFFECTED}

    assert affected(without) == {MANIFESTS}
    assert affected(with_playbill) == {MANIFESTS, DOCUMENTS, PERFORMED}


def test_cls_d70_worked_example_der_zerbrochene_krug() -> None:
    """[MOCHO] WEMI alignment's reference case: trial bd4b265 playbill 7MCO4ZMHAU5WEJOJ3B2IKVLUNAFGDY3L
    (sector 1, htype_026, hasType Text and Theaterzettel) linked to GND 4099275-5."""
    obj = "7MCO4ZMHAU5WEJOJ3B2IKVLUNAFGDY3L"
    playbill = {"obj_id": obj, "status": "linked", "gnd_uri": "https://d-nb.info/gnd/4099275-5",
                "matched_span_source": "isbd_title", "type_group": "work", "link_kind": "performance"}  # fmt: skip
    work_graph = f"<{GRAPH_WORK}>"
    triples = {t for t, g in linking.data_quads([playbill], rf.RUN_ID, linking.GraphCounts()) if g == work_graph}
    record = f"<https://gemea.ise.fiz-karlsruhe.de/mocho/{obj}>"
    performance = f"<https://gemea.ise.fiz-karlsruhe.de/mocho/{obj}/performance>"
    work = "<https://gemea.ise.fiz-karlsruhe.de/work/4099275-5>"

    assert (record, DOCUMENTS, performance) in triples
    assert (performance, RDF_TYPE, F31) in triples
    assert (performance, PERFORMED, work) in triples
    assert (work, "<http://www.w3.org/2004/02/skos/core#exactMatch>", "<https://d-nb.info/gnd/4099275-5>") in triples
    assert (record, MANIFESTS, work) not in triples
    # this row has no dc_issued column (links before a9303af): no date; cast is a follow-up
    assert {(p, o) for s, p, o in triples if s == performance} == {(RDF_TYPE, F31), (PERFORMED, work)}


# --- Performance dates (cls-D70 fourth and sixth amendments; werk-linking-spec §5.2 "Playbills") ---

OCCURRED_AT = "<http://www.europeana.eu/schemas/edm/occurredAt>"
TIME_SPAN = "<http://www.europeana.eu/schemas/edm/TimeSpan>"
BEGIN = "<http://www.europeana.eu/schemas/edm/begin>"
END = "<http://www.europeana.eu/schemas/edm/end>"
KRUG = "7MCO4ZMHAU5WEJOJ3B2IKVLUNAFGDY3L"


def playbill(obj: str = "P" * 32, issued: str | None = '["1951-01-23"]', **extra: str) -> dict[str, str]:
    row_ = {"obj_id": obj, "status": "linked", "gnd_uri": "https://d-nb.info/gnd/4099275-5",
            "matched_span_source": "isbd_title", "type_group": "work", "link_kind": "performance", **extra}  # fmt: skip
    if issued is not None:
        row_["dc_issued"] = issued
    return row_


def quads_of(rows: list[dict[str, str]], counts: linking.GraphCounts | None = None) -> list[tuple[tuple[str, str, str], str]]:
    return list(linking.data_quads(rows, rf.RUN_ID, counts or linking.GraphCounts()))


def test_worked_example_with_its_issued_date_gets_link_and_time_span_in_both_graphs_in_order() -> None:
    record = f"<https://gemea.ise.fiz-karlsruhe.de/mocho/{KRUG}>"
    performance = f"<https://gemea.ise.fiz-karlsruhe.de/mocho/{KRUG}/performance>"
    span = f"<https://gemea.ise.fiz-karlsruhe.de/mocho/{KRUG}/performance/time-span>"
    work = "<https://gemea.ise.fiz-karlsruhe.de/work/4099275-5>"
    expected = [
        (record, DOCUMENTS, performance),
        (performance, RDF_TYPE, F31),
        (performance, PERFORMED, work),
        (performance, OCCURRED_AT, span),
        (span, RDF_TYPE, TIME_SPAN),
        (span, BEGIN, '"1951-01-23"'),
        (span, END, '"1951-01-23"'),
    ]
    quads = quads_of([playbill(KRUG)])
    for graph in (f"<{GRAPH_WORK}/{rf.RUN_ID}/rule-span>", f"<{GRAPH_WORK}>"):
        assert [t for t, g in quads if g == graph][:7] == expected


def test_time_span_is_one_iri_in_both_graphs_and_no_blank_node_is_written() -> None:
    quads = quads_of([playbill()])
    spans = {(t[2], g) for t, g in quads if t[1] == OCCURRED_AT}
    assert {s for s, _ in spans} == {"<https://gemea.ise.fiz-karlsruhe.de/mocho/" + "P" * 32 + "/performance/time-span>"}
    assert len(spans) == 2
    assert not any(term.startswith("_:") for t, _ in quads for term in t)


def test_year_value_is_both_bounds_unchanged() -> None:
    bounds = {(t[1], t[2]) for t, _ in quads_of([playbill(issued='["1776"]')]) if t[1] in (BEGIN, END)}
    assert bounds == {(BEGIN, '"1776"'), (END, '"1776"')}


def test_quote_and_backslash_in_the_value_are_escaped() -> None:
    begin = {t[2] for t, _ in quads_of([playbill(issued='["um \\"1830\\" \\\\ 1831"]')]) if t[1] == BEGIN}
    assert begin == {'"um \\"1830\\" \\\\ 1831"'}


@pytest.mark.parametrize(("issued", "state"), [("[]", "undated"), (None, "undated"), ('["1832", "1835"]', "several")])
def test_no_or_several_values_give_the_link_without_a_date(issued: str | None, state: str) -> None:
    counts = linking.GraphCounts()
    quads = quads_of([playbill(issued=issued)], counts)
    assert not any(t[1] == OCCURRED_AT for t, _ in quads)
    assert any(t[1] == DOCUMENTS for t, _ in quads)
    assert counts.dates == {"dated": 0, "undated": 0, "several": 0, state: 1}


def test_counts_add_up_to_the_performance_link_rows() -> None:
    counts = linking.GraphCounts()
    rows = [playbill("P" * 32), playbill("Q" * 32, issued="[]"), playbill("R" * 32, issued='["1", "2"]'),
            row("A", "work", gnd="2"), {**playbill("S" * 32, issued="nonsense"), "status": "no_candidate"}]  # fmt: skip
    quads_of(rows, counts)
    assert counts.dates == {"dated": 1, "undated": 1, "several": 1}
    assert sum(counts.dates.values()) == counts.kinds["performance"] == 3


@pytest.mark.parametrize(
    ("issued", "message"),
    [
        ("", "is not a JSON array"),
        ("1951-01-23", "is not a JSON array"),
        ('{"a": "1951"}', "not a JSON array of strings"),
        ("[1951]", "not a JSON array of strings"),
        ('[""]', "holds an empty value"),
        ('["  "]', "holds an empty value"),
        ('["\\ud800"]', "no valid UTF-8"),
    ],
)
def test_malformed_dc_issued_on_a_linked_playbill_stops_with_line_number(issued: str, message: str) -> None:
    with pytest.raises(linking.RowError, match=f"line 3: dc_issued .*{message}"):
        quads_of([row("A", "work"), playbill(issued=issued)])


def test_malformed_dc_issued_on_a_manifestation_row_is_not_read() -> None:
    quads = quads_of([{**row("A", "work"), "link_kind": "manifestation", "dc_issued": "nonsense"}])
    assert not any(t[1] == OCCURRED_AT for t, _ in quads)


def test_second_performance_row_for_the_same_object_stops() -> None:
    with pytest.raises(linking.RowError, match="line 3: obj_id P+ has a second performance row"):
        quads_of([playbill(), playbill(issued='["1952"]')])


def test_affected_predicates_do_not_list_the_date_predicates(facts: run_files.RunFacts) -> None:
    counts = linking.GraphCounts()
    quads_of([*rf.LINKS, playbill()], counts)
    affected = {o for s, p, o in linking.linking_triples(facts, counts) if p == AFFECTED}
    assert affected == {MANIFESTS, DOCUMENTS, PERFORMED}
