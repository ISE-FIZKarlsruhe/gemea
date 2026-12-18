"""Tests for build_graphs_release.py."""
from __future__ import annotations

import gzip
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from build_graphs_release import graph_of, main, sha256_of, void_turtle

G = "<https://gemea.ise.fiz-karlsruhe.de/graph/{}>"
SHA = "a" * 64


def write_inputs(tmp_path: Path, lines: list[str]) -> tuple[Path, Path]:
    nq = tmp_path / "run.nq"
    nq.write_text("\n".join(lines) + "\n", encoding="utf-8")
    stats = tmp_path / "run-stats.json"
    stats.write_text('{"records": {"processed": 2}}', encoding="utf-8")
    return nq, stats


def args(nq: Path, stats: Path, out: Path, *extra: str) -> list[str]:
    return ["--nq", str(nq), "--stats", str(stats), "--commit", "abc1234", "--input-sha256", SHA,
            "--outdir", str(out), "--mocho-version", "2.0", "--release-date", "2026-12-17", *extra]


LINES = [
    f"<urn:a> <urn:p> <urn:o> {G.format('mocho')} .",
    f'<urn:a> <urn:p> "x . y" {G.format("ddbedm")} .',
    f"<urn:b> <urn:p> <urn:o> {G.format('mocho')} .",
]


@pytest.mark.parametrize("line, expected", [
    (f"<urn:a> <urn:p> <urn:o> {G.format('mocho')} .", "mocho"),
    (f'<urn:a> <urn:p> "lit" {G.format("prov")} .', "prov"),
    ("<urn:a> <urn:p> <urn:o> <https://gemea.ise.fiz-karlsruhe.de/graph/mocho/RUN1> .", "mocho"),
    ("<urn:a> <urn:p> <urn:o> .", None),
    ("<urn:a> <urn:p> <urn:o> <http://example.org/g> .", None),
])
def test_graph_of(line: str, expected: str | None) -> None:
    assert graph_of(line) == expected


def test_main_writes_one_gzip_per_graph_with_checksums_and_manifest(tmp_path: Path) -> None:
    nq, stats = write_inputs(tmp_path, LINES[:3] + ["<urn:a> <urn:p> <urn:o> ."])
    out = tmp_path / "release"

    assert main(args(nq, stats, out)) == 0

    with gzip.open(out / "gemea-mocho.nq.gz", "rt", encoding="utf-8") as f:
        assert f.read().splitlines() == [LINES[0], LINES[2]]
    with gzip.open(out / "gemea-ddbedm.nq.gz", "rt", encoding="utf-8") as f:
        assert f.read().splitlines() == [LINES[1]]
    sums = (out / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    assert sums == sorted(f"{sha256_of(out / n)}  {n}" for n in ("gemea-ddbedm.nq.gz", "gemea-mocho.nq.gz"))
    manifest = json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["lines_per_graph"] == {"ddbedm": 1, "mocho": 2}
    assert manifest["lines_without_graph"] == 1
    assert manifest["gemea_commit"] == "abc1234"
    assert (out / "run-stats.json").read_text(encoding="utf-8") == stats.read_text(encoding="utf-8")
    assert not list(out.glob("*.tmp"))


def test_checksums_verify_with_sha256sum(tmp_path: Path) -> None:
    nq, stats = write_inputs(tmp_path, LINES[:2])
    out = tmp_path / "release"
    main(args(nq, stats, out))
    cmd = ["sha256sum", "-c", "SHA256SUMS"] if shutil.which("sha256sum") else ["shasum", "-a", "256", "-c", "SHA256SUMS"]

    result = subprocess.run(cmd, cwd=out, capture_output=True, text=True, check=False)

    assert result.returncode == 0, result.stdout + result.stderr


def test_existing_release_is_not_overwritten_without_force(tmp_path: Path) -> None:
    nq, stats = write_inputs(tmp_path, LINES[:2])
    out = tmp_path / "release"
    main(args(nq, stats, out))
    before = (out / "SHA256SUMS").read_text(encoding="utf-8")

    with pytest.raises(SystemExit):
        main(args(nq, stats, out))
    assert (out / "SHA256SUMS").read_text(encoding="utf-8") == before
    assert main(args(nq, stats, out, "--force")) == 0


def test_dry_run_writes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    nq, stats = write_inputs(tmp_path, LINES[:3])
    out = tmp_path / "release"

    assert main(args(nq, stats, out, "--dry-run")) == 0

    assert not out.exists()
    assert json.loads(capsys.readouterr().out)["lines_per_graph"] == {"ddbedm": 1, "mocho": 2}


@pytest.mark.parametrize("bad", ["--input-sha256", "--nq"])
def test_bad_input_exits(tmp_path: Path, bad: str) -> None:
    nq, stats = write_inputs(tmp_path, LINES[:1])
    argv = args(nq, stats, tmp_path / "release")
    i = argv.index(bad)
    argv[i + 1] = "xyz" if bad == "--input-sha256" else str(tmp_path / "missing.nq")

    with pytest.raises(SystemExit):
        main(argv)


def test_same_input_gives_the_same_bytes(tmp_path: Path) -> None:
    nq, stats = write_inputs(tmp_path, LINES)
    main(args(nq, stats, tmp_path / "one"))
    main(args(nq, stats, tmp_path / "two"))

    assert (tmp_path / "one" / "SHA256SUMS").read_text() == (tmp_path / "two" / "SHA256SUMS").read_text()


def test_manifest_names_the_mocho_version(tmp_path: Path) -> None:
    nq, stats = write_inputs(tmp_path, LINES)
    out = tmp_path / "release"
    main(args(nq, stats, out))

    manifest = json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["mocho_version"] == "2.0"
    assert manifest["mocho_version_iri"] == "https://w3id.org/mocho/releases/2.0/mocho.owl"
    assert manifest["mocho_ontology_iri"] == "https://w3id.org/mocho/mocho.owl"
    assert manifest["release_date"] == "2026-12-17"


def test_void_dcat_parses_and_matches_the_manifest(tmp_path: Path) -> None:
    rdflib = pytest.importorskip("rdflib")
    nq, stats = write_inputs(tmp_path, LINES)
    out = tmp_path / "release"
    main(args(nq, stats, out, "--download-base", "https://example.org/files/"))

    g = rdflib.Graph().parse(out / "void.ttl", format="turtle", publicID="https://example.org/files/void.ttl")
    VOID = rdflib.Namespace("http://rdfs.org/ns/void#")
    DCAT = rdflib.Namespace("http://www.w3.org/ns/dcat#")
    SPDX = rdflib.Namespace("http://spdx.org/rdf/terms#")
    mocho = rdflib.URIRef("https://gemea.ise.fiz-karlsruhe.de/graph/mocho")
    assert int(g.value(mocho, VOID.triples)) == 2
    release = rdflib.URIRef("https://example.org/files/void.ttl#release")
    assert int(g.value(release, VOID.triples)) == 3
    sums = dict(reversed(line.split("  ")) for line in (out / "SHA256SUMS").read_text().splitlines())
    dists = list(g.objects(release, DCAT.distribution))
    assert len(dists) == 2
    for d in dists:
        name = str(g.value(d, rdflib.URIRef("http://purl.org/dc/terms/title")))
        checksum = g.value(d, SPDX.checksum)
        assert str(g.value(checksum, SPDX.checksumValue)) == sums[name]
        assert str(g.value(d, DCAT.downloadURL)) == f"https://example.org/files/{name}"


def test_no_download_url_without_a_base(tmp_path: Path) -> None:
    nq, stats = write_inputs(tmp_path, LINES[:1])
    out = tmp_path / "release"
    main(args(nq, stats, out))

    assert "downloadURL" not in (out / "void.ttl").read_text(encoding="utf-8")


def test_extra_file_gets_checksum_manifest_entry_and_distribution(tmp_path: Path) -> None:
    nq, stats = write_inputs(tmp_path, LINES[:1])
    out = tmp_path / "release"
    out.mkdir()
    (out / "shacl-report-mocho.ttl.gz").write_bytes(gzip.compress(b"<urn:a> <urn:b> <urn:c> .\n", mtime=0))

    main(args(nq, stats, out, "--extra", "shacl-report-mocho.ttl.gz"))

    assert "shacl-report-mocho.ttl.gz" in (out / "SHA256SUMS").read_text()
    names = [f["name"] for f in json.loads((out / "MANIFEST.json").read_text())["files"]]
    assert names == ["gemea-mocho.nq.gz", "shacl-report-mocho.ttl.gz"]
    assert "text/turtle" in (out / "void.ttl").read_text()


@pytest.mark.parametrize("flag, value", [("--release-date", "17.12.2026"), ("--mocho-version", "v2"),
                                         ("--extra", "missing.ttl.gz")])
def test_bad_release_arguments_exit(tmp_path: Path, flag: str, value: str) -> None:
    nq, stats = write_inputs(tmp_path, LINES[:1])
    argv = args(nq, stats, tmp_path / "release")
    if flag in argv:
        argv[argv.index(flag) + 1] = value
    else:
        argv += [flag, value]

    with pytest.raises(SystemExit):
        main(argv)


ID_A = "A" * 32
ID_B = "B" * 32


def write_dump(tmp_path: Path, item_ids: list[object]) -> tuple[Path, str]:
    """Transform input in JSON Lines, one record per ID; returns its path and SHA-256."""
    dump = tmp_path / "items.json"
    dump.write_text("".join(json.dumps({"properties": {"item-id": i}}) + "\n" for i in item_ids),
                    encoding="utf-8")
    return dump, sha256_of(dump)


def ids_args(nq: Path, stats: Path, out: Path, dump: Path, sha: str) -> list[str]:
    argv = args(nq, stats, out, "--ids", str(dump))
    argv[argv.index("--input-sha256") + 1] = sha
    return argv


def test_ids_writes_sorted_gzipped_list_with_checksum_and_manifest_count(tmp_path: Path) -> None:
    nq, stats = write_inputs(tmp_path, LINES[:1])
    dump, sha = write_dump(tmp_path, [ID_B, ID_A])
    out = tmp_path / "release"

    assert main(ids_args(nq, stats, out, dump, sha)) == 0

    assert gzip.decompress((out / "gemea-ids.txt.gz").read_bytes()).decode() == f"{ID_A}\n{ID_B}\n"
    manifest = json.loads((out / "MANIFEST.json").read_text())
    assert manifest["object_ids"] == 2
    assert "gemea-ids.txt.gz" in [f["name"] for f in manifest["files"]]
    assert "gemea-ids.txt.gz" in (out / "SHA256SUMS").read_text()
    assert "text/plain" in (out / "void.ttl").read_text()
    assert sorted(p.name for p in out.iterdir() if p.name.endswith(".tmp")) == []


def test_ids_list_is_byte_identical_across_input_orders(tmp_path: Path) -> None:
    nq, stats = write_inputs(tmp_path, LINES[:1])
    results = []
    for n, order in enumerate(([ID_A, ID_B], [ID_B, ID_A])):
        folder = tmp_path / str(n)
        folder.mkdir()
        dump, sha = write_dump(folder, order)
        main(ids_args(nq, stats, folder / "release", dump, sha))
        results.append((folder / "release" / "gemea-ids.txt.gz").read_bytes())

    assert results[0] == results[1]


def test_without_ids_the_manifest_has_no_count(tmp_path: Path) -> None:
    nq, stats = write_inputs(tmp_path, LINES[:1])
    out = tmp_path / "release"
    main(args(nq, stats, out))

    assert json.loads((out / "MANIFEST.json").read_text())["object_ids"] is None
    assert not (out / "gemea-ids.txt.gz").exists()


@pytest.mark.parametrize("item_ids, wrong_sha", [
    ([ID_A, ID_B], True),          # input is not the run's input
    ([ID_A], False),               # 1 ID, but the run processed 2 records
    ([ID_A, ID_A], False),         # duplicate ID
    ([ID_A, "not-an-id"], False),  # malformed ID
    ([ID_A, None], False),         # no ID
])
def test_bad_id_input_exits_without_writing_the_list(tmp_path: Path, item_ids: list[object],
                                                     wrong_sha: bool) -> None:
    nq, stats = write_inputs(tmp_path, LINES[:1])
    dump, sha = write_dump(tmp_path, item_ids)
    out = tmp_path / "release"

    with pytest.raises(SystemExit) as exit_info:
        main(ids_args(nq, stats, out, dump, SHA if wrong_sha else sha))

    assert exit_info.value.code == 1
    assert sorted(p.name for p in out.glob("gemea-ids*")) == []
    assert sorted(p.name for p in out.glob("gemea-*.nq.gz")) == []  # stopped before the split


# --from-sums: void.ttl from a served release's SHA256SUMS and the served per-graph counts

REPO = Path(__file__).resolve().parents[3]
RUN = "work/20261217T110820Z/rule-span"
SUMS_PATHS = ["duckdb/prov.duckdb", "nq/s1.nq", "nq/s1-500.nq", "nq/ontology/ontology-mocho-2.0.nq",
              "patches/gnd-work-links-20261217.nq", "patches/gnd-work-links-20261217.nq.sha256",
              "stats/s1-stats.json"]
SELECTED = ["nq/s1.nq", "nq/s1-500.nq", "nq/ontology/ontology-mocho-2.0.nq", "patches/gnd-work-links-20261217.nq"]
COUNTS_HEADER = "rank,graph_iri,graph,level,written_transform,written_patches,written,served,pct_served_of_written,pct_of_all"
COUNTS_ROWS = [
    "1,x,ddbedm,top,10,0,10,9,90.0,1",
    "2,x,mocho,top,8,1,9,7,77.0,1",
    "4,x,work,top,0,3,3,3,100.0,1",
    "5,x,lang-title,top,NULL,NULL,NULL,2,NULL,0",
    f"6,x,{RUN},run,0,2,2,2,100.0,0",
    "90,NULL,sum_top_level,check,NULL,NULL,NULL,21,NULL,1",
    "91,NULL,ALL,check,NULL,NULL,NULL,20,NULL,100.0",
]


def digest_of(name: str) -> str:
    return hashlib.sha256(name.encode()).hexdigest()


def write_sums_inputs(tmp_path: Path, sums_lines: list[str] | None = None,
                      count_rows: list[str] | None = None) -> tuple[Path, Path, Path]:
    out = tmp_path / "release"
    out.mkdir(parents=True)
    sums = out / "SHA256SUMS"
    lines = sums_lines if sums_lines is not None else [f"{digest_of(n)}  {n}" for n in SUMS_PATHS]
    sums.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    (out / "README.md").write_text("# release\n", encoding="utf-8")
    counts = tmp_path / "counts.csv"
    rows = count_rows if count_rows is not None else COUNTS_ROWS
    counts.write_text("\n".join([COUNTS_HEADER, *rows]) + "\n", encoding="utf-8")
    return sums, counts, out


def sums_args(sums: Path, counts: Path, out: Path, *extra: str) -> list[str]:
    return ["--from-sums", str(sums), "--graph-counts", str(counts), "--outdir", str(out), "--commit", "859b083",
            "--mocho-version", "2.0", "--release-date", "2026-12-17", "--title", "T",
            "--download-base", "https://example.org/dl/", "--sparql-endpoint", "https://example.org/sparql",
            "--landing-page", "https://example.org/", *extra]


def exit_code(argv: list[str]) -> object:
    with pytest.raises(SystemExit) as info:
        main(argv)
    return info.value.code


def test_from_sums_lists_one_subset_per_graph_and_only_the_served_rdf_files(tmp_path: Path) -> None:
    sums, counts, out = write_sums_inputs(tmp_path)

    assert main(sums_args(sums, counts, out)) == 0

    ttl = (out / "void.ttl").read_text(encoding="utf-8")
    for graph, n in [("ddbedm", 9), ("mocho", 7), ("work", 3), ("lang-title", 2), (RUN, 2),
                     ("ontology/mocho", 39606), ("ontology/ddbedm", 755)]:
        assert f"<https://gemea.ise.fiz-karlsruhe.de/graph/{graph}> a void:Dataset ;\n    void:triples {n} " in ttl
    for name in SELECTED:
        assert f"dcat:distribution <#{name}>" in ttl
        assert f'spdx:checksumValue "{digest_of(name)}"^^xsd:hexBinary' in ttl
    assert ".sha256" not in ttl and "stats/" not in ttl and "duckdb/" not in ttl
    assert not (out / "MANIFEST.json").exists()


def test_from_sums_release_total_is_the_all_row_not_the_sum(tmp_path: Path) -> None:
    sums, counts, out = write_sums_inputs(tmp_path)
    main(sums_args(sums, counts, out))

    release = (out / "void.ttl").read_text(encoding="utf-8").split("\n\n")[1]
    assert "    void:triples 20 ;" in release


def test_from_sums_run_graph_name_keeps_its_slashes(tmp_path: Path) -> None:
    sums, counts, out = write_sums_inputs(tmp_path)
    main(sums_args(sums, counts, out))

    assert f"void:subset <https://gemea.ise.fiz-karlsruhe.de/graph/{RUN}>" in (out / "void.ttl").read_text()


def test_from_sums_output_parses_and_distribution_fragments_resolve(tmp_path: Path) -> None:
    rdflib = pytest.importorskip("rdflib")
    sums, counts, out = write_sums_inputs(tmp_path)
    main(sums_args(sums, counts, out))

    base = "https://example.org/dl/void.ttl"
    g = rdflib.Graph().parse(out / "void.ttl", format="turtle", publicID=base)
    VOID = rdflib.Namespace("http://rdfs.org/ns/void#")
    DCAT = rdflib.Namespace("http://www.w3.org/ns/dcat#")
    DCT = rdflib.Namespace("http://purl.org/dc/terms/")
    release = rdflib.URIRef(base + "#release")
    s1 = rdflib.URIRef(base + "#nq/s1.nq")
    assert (release, DCAT.distribution, s1) in g
    assert str(g.value(s1, DCAT.downloadURL)) == "https://example.org/dl/nq/s1.nq"
    assert g.value(s1, DCAT.compressFormat) is None
    assert len(list(g.objects(release, VOID.dataDump))) == len(list(g.objects(release, DCAT.distribution))) == 4
    assert str(g.value(release, VOID.sparqlEndpoint)) == "https://example.org/sparql"
    assert str(g.value(release, DCAT.landingPage)) == "https://example.org/"
    assert str(g.value(release, DCT.publisher)) == "https://www.fiz-karlsruhe.de/"
    work = rdflib.URIRef("https://gemea.ise.fiz-karlsruhe.de/graph/work")
    assert "not part of the nq/ dump" in str(g.value(work, DCT.description))
    assert g.value(release, DCT.description) is not None


def test_from_sums_without_sizes_writes_no_byte_size(tmp_path: Path) -> None:
    sums, counts, out = write_sums_inputs(tmp_path)
    main(sums_args(sums, counts, out))

    assert "byteSize" not in (out / "void.ttl").read_text()


def test_from_sums_with_sizes_writes_them_and_a_missing_path_exits_2(tmp_path: Path) -> None:
    sums, counts, out = write_sums_inputs(tmp_path)
    sizes = tmp_path / "sizes.txt"
    sizes.write_text("".join(f"{n + 1}  {name}\n" for n, name in enumerate(SELECTED)), encoding="utf-8")
    assert main(sums_args(sums, counts, out, "--sizes", str(sizes))) == 0
    assert '"1"^^xsd:nonNegativeInteger' in (out / "void.ttl").read_text()

    sizes.write_text(f"1  {SELECTED[0]}\n", encoding="utf-8")
    assert exit_code(sums_args(sums, counts, out, "--sizes", str(sizes), "--force")) == 2


def test_from_sums_selected_path_without_media_type_exits_2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import build_graphs_release
    monkeypatch.setattr(build_graphs_release, "MEDIA_TYPES",
                        {k: v for k, v in build_graphs_release.MEDIA_TYPES.items() if k != ".nq"})
    sums, counts, out = write_sums_inputs(tmp_path)

    assert exit_code(sums_args(sums, counts, out)) == 2
    assert not (out / "void.ttl").exists()


@pytest.mark.parametrize("bad_row", ["7,x,,top,0,0,0,1,0,0", "7,x,Work Graph,top,0,0,0,1,0,0",
                                     "7,x,ddbedm,top,0,0,0,1,0,0"])
def test_from_sums_missing_malformed_or_duplicate_graph_name_exits_2(tmp_path: Path, bad_row: str) -> None:
    sums, counts, out = write_sums_inputs(tmp_path, count_rows=[*COUNTS_ROWS, bad_row])

    assert exit_code(sums_args(sums, counts, out)) == 2


@pytest.mark.parametrize("bad_line", [f"{'a' * 63}  nq/s2.nq", f"{'a' * 64}  ../nq/s2.nq", f"{'a' * 64}  /nq/s2.nq",
                                      f"{digest_of('nq/s1.nq')}  nq/s1.nq"])
def test_from_sums_malformed_unsafe_or_duplicate_sums_line_exits_2(tmp_path: Path, bad_line: str) -> None:
    lines = [f"{digest_of(n)}  {n}" for n in SUMS_PATHS] + [bad_line]
    sums, counts, out = write_sums_inputs(tmp_path, sums_lines=lines)

    assert exit_code(sums_args(sums, counts, out)) == 2


@pytest.mark.parametrize("extra", [["--nq", "x.nq"], ["--stats", "s.json"], ["--input-sha256", SHA],
                                   ["--ids", "i.json"], ["--extra", "f.ttl.gz"]])
def test_from_sums_with_a_split_mode_flag_exits_2(tmp_path: Path, extra: list[str]) -> None:
    sums, counts, out = write_sums_inputs(tmp_path)

    assert exit_code(sums_args(sums, counts, out, *extra)) == 2


def test_from_sums_keeps_void_unless_forced_and_touches_nothing_else(tmp_path: Path) -> None:
    sums, counts, out = write_sums_inputs(tmp_path)
    (out / "void.ttl").write_text("old\n", encoding="utf-8")
    before = {p.name: p.read_bytes() for p in out.iterdir()}

    assert exit_code(sums_args(sums, counts, out)) == 1
    assert (out / "void.ttl").read_text() == "old\n"

    assert main(sums_args(sums, counts, out, "--force")) == 0
    after = {p.name: p.read_bytes() for p in out.iterdir()}
    assert sorted(after) == sorted(before)
    assert [n for n in after if after[n] != before[n]] == ["void.ttl"]


def test_from_sums_without_graph_counts_exits_2(tmp_path: Path) -> None:
    sums, counts, out = write_sums_inputs(tmp_path)
    argv = sums_args(sums, counts, out)
    i = argv.index("--graph-counts")
    del argv[i:i + 2]

    assert exit_code(argv) == 2


@pytest.mark.parametrize("rows", [COUNTS_ROWS[:-1], [*COUNTS_ROWS[:-1], "91,NULL,ALL,check,NULL,NULL,NULL,NULL,NULL,1"],
                                  ["1,x,ddbedm,top,10,0,10,9.5,90.0,1", COUNTS_ROWS[-1]]])
def test_from_sums_counts_without_all_or_with_non_integer_served_exits_2(tmp_path: Path, rows: list[str]) -> None:
    sums, counts, out = write_sums_inputs(tmp_path, count_rows=rows)

    assert exit_code(sums_args(sums, counts, out)) == 2


def test_from_sums_dry_run_prints_counts_and_writes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sums, counts, out = write_sums_inputs(tmp_path)

    assert main(sums_args(sums, counts, out, "--dry-run")) == 0

    report = json.loads(capsys.readouterr().out)
    assert report["distributions"] == 4
    assert report["release_triples"] == 20
    assert report["subsets"]["ontology/ddbedm"] == 755
    assert not (out / "void.ttl").exists()


def test_from_sums_download_base_trailing_slash_does_not_matter(tmp_path: Path) -> None:
    texts = []
    for n, base in enumerate(("https://example.org/dl", "https://example.org/dl/")):
        sums, counts, out = write_sums_inputs(tmp_path / str(n))
        argv = sums_args(sums, counts, out)
        argv[argv.index("--download-base") + 1] = base
        main(argv)
        texts.append((out / "void.ttl").read_bytes())

    assert texts[0] == texts[1]


def test_split_mode_without_required_flags_exits_2(tmp_path: Path) -> None:
    nq, stats = write_inputs(tmp_path, LINES[:1])
    argv = args(nq, stats, tmp_path / "release")
    i = argv.index("--nq")
    del argv[i:i + 2]

    assert exit_code(argv) == 2


def test_goethe_faust_void_is_byte_identical() -> None:
    folder = REPO / "releases" / "graphs-v2.0-goethe-faust"
    if not (folder / "MANIFEST.json").is_file():
        pytest.skip("Goethe-Faust release folder not present")
    manifest = json.loads((folder / "MANIFEST.json").read_text(encoding="utf-8"))

    # The folder was built with --download-base, so its void.ttl carries a dcat:downloadURL per file.
    text = void_turtle(
        manifest,
        "GeMeA graphs v2.0 (Goethe-Faust corpus, MOCHO v2.0)",
        "https://gemea.ise.fiz-karlsruhe.de/downloads/goethe-faust/",
    )

    assert text.encode("utf-8") == (folder / "void.ttl").read_bytes()
