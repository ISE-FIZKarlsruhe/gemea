# queries/

Saved queries of GEMEA, one file per query, grouped by language and topic.

| Folder | Language | Runs on | Guide |
|---|---|---|---|
| `sparql/` | SPARQL | the public GEMEA endpoint `https://gemea.ise.fiz-karlsruhe.de/sparql` | [sparql/README.md](sparql/README.md) |
| `sql/eswc-2027/` | DuckDB SQL | the TSV results of the `sparql/eswc-2027/u2_goethe_museum_records*` queries | the header of each file |
| `sql/nerl-gnd/` | DuckDB SQL | the GND Work-link N-Quads and the Werk-linking input of the v2.0 run (not distributed) | the header of the file |
| `sql/analysis/` | DuckDB SQL | Parquet tables extracted from the DDB data dump, or saved results of the transform and of SPARQL counts (neither distributed with this repository) | the header of each file |

The SQL files document how the counts in the GEMEA papers were computed: objects per sector, triples per named graph, the rights properties per node type, where the gap between two GEMEA v1.0 triple totals comes from (`triple_count_gap.sql`), and which records name a "Zeichner" (drawer) on a map, for the agent-role mapping (`agent_role_zeichner_map_signal.sql`).
`sql/eswc-2027/u2_maker_title_pattern_rev2.sql` counts, among the museum records of ESWC 2027 use case 2 that name Goethe as creator or contributor, those whose title has the form "<maker>: Johann Wolfgang von Goethe" (Goethe depicted, not the maker).
`sql/analysis/` holds the full set of saved analysis queries over the DDB data (280 files); the counts of the ESWC 2027 resource paper come from `objects_per_sector.sql`, `named_graph_triples_index.sql`, `named_graph_triples_index_v20_served.sql`, `triple_count_v2_delta.sql`, `rights_property_by_node.sql` and `sql/nerl-gnd/work_triples_by_sector_v2.0.sql`.
They run with DuckDB; each file names its input in its header.
