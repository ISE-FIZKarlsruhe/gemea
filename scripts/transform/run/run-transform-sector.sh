#!/usr/bin/env bash
# Purpose:   Transform a single sector SQLite database with N parallel workers, then merge.
#            --test mode uses a JSONL file instead of SQLite (splits file into worker chunks).
# Usage:     bash scripts/transform/run/run-transform-sector.sh [OPTIONS]
#              --sector SECTOR    SQLite stem, e.g. s2          (default: s2)
#              --sqlite-dir DIR   Directory with <sector>.sqlite (default: /data/gemea/sqlite)
#              --scripts-dir DIR  Path to gemea/scripts/ (holds the transform package; default: the scripts/ folder that holds this script)
#              --version VER      Output version tag              (default: YYYYMMDD today)
#              --workers N        Parallel worker count           (default: 50; 5 in --test mode)
#              --prov-db FILE     Path to prov.duckdb from prescan (optional; passed to each worker)
#              --agent-links FILE Agent link table DuckDB (optional; passed to each worker; must open read-only
#                                 with this script's Python duckdb, else exit 1 before any worker starts)
#              --pt-cho-links FILE PhysicalThing → CHO link table CSV (optional; passed to each worker)
#              --agent-uris FILE  Agent label set DuckDB from phase 0, table agent_labels(uri, label) (optional;
#                                 passed to each worker; agent_labels must be readable and not empty, else exit 1)
#              --merge            Merge stats + werk_staging after workers finish (default: off)
#              --merge-all        Merge stats + werk_staging + .nq after workers finish
#              --output-dir DIR   Override output directory (default: derived from mode)
#              --test             JSONL mode: input items-all-goethe-faust.json,
#                                 output /data/gemea/www/downloads/gemea/<version>/, 5 workers
# Inputs:    <sqlite-dir>/<sector>.sqlite  (normal mode)
#            $GOETHE_FAUST_DIR/data/items-all-goethe-faust.json  (--test mode; GOETHE_FAUST_DIR defaults to <scripts-dir>/../../goethe-faust)
# Outputs:   /data/gemea/www/downloads/gemea/<version>/nq/<sector>.nq       (--merge-all)
#            /data/gemea/www/downloads/gemea/<version>/<sector>-stats.json
#            /data/gemea/www/downloads/gemea/<version>/<sector>-werk-staging.duckdb
#            /data/gemea/www/downloads/gemea/<version>/<sector>-errors.jsonl
#            /data/gemea/www/downloads/gemea/<version>/<sector>.log
# Deps:      python3; duckdb (pip install duckdb) for .duckdb merge; split (coreutils)
# Assumes:   Config files at <scripts-dir>/../config/transform/

set -euo pipefail

# ── Defaults ──────────────────────────────────────────────────────────────────
SECTOR=s2
SQLITE_DIR=/data/gemea/sqlite
SCRIPTS_DIR=$(cd "$(dirname "$0")/../.." && pwd)
VERSION=$(date '+%Y%m%d')
WORKERS=50
PROV_DB=""
AGENT_LINKS=""
PT_CHO_LINKS=""
AGENT_URIS=""
MERGE=true
MERGE_ALL=false
TEST=false
OUTPUT_DIR=""

# ── Arg parsing ───────────────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
  case "$1" in
    --sector)     SECTOR="$2";      shift 2 ;;
    --sqlite-dir) SQLITE_DIR="$2";  shift 2 ;;
    --scripts-dir)SCRIPTS_DIR="$2"; shift 2 ;;
    --version)    VERSION="$2";     shift 2 ;;
    --workers)    WORKERS="$2";     shift 2 ;;
    --prov-db)    PROV_DB="$2";     shift 2 ;;
    --agent-links)  AGENT_LINKS="$2";  shift 2 ;;
    --pt-cho-links) PT_CHO_LINKS="$2"; shift 2 ;;
    --agent-uris)   AGENT_URIS="$2";   shift 2 ;;
    --merge)       MERGE=true;        shift 1 ;;
    --merge-all)   MERGE_ALL=true;   shift 1 ;;
    --test)        TEST=true;        shift 1 ;;
    --output-dir)  OUTPUT_DIR="$2";  shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 1 ;;
  esac
done

# ── Derived paths ──────────────────────────────────────────────────────────────
ROOT="$(cd "$SCRIPTS_DIR/.." && pwd)"
CFG="$ROOT/config/transform"
# absolute path: the duckdb check below runs before any cd into $SCRIPTS_DIR
PYTHON=$( [[ -x "$ROOT/.venv/bin/python3" ]] && echo "$ROOT/.venv/bin/python3" || echo python3 )

if [[ "$TEST" == "true" ]]; then
  [[ "$WORKERS" -eq 50 ]] && WORKERS=5   # apply test default only if not explicitly overridden
  JSONL="${GOETHE_FAUST_DIR:-$ROOT/../goethe-faust}/data/items-all-goethe-faust.json"
  OUT="${OUTPUT_DIR:-/data/gemea/www/downloads/gemea/$VERSION}"
else
  DB="$SQLITE_DIR/${SECTOR}.sqlite"
  OUT="${OUTPUT_DIR:-/data/gemea/www/downloads/gemea/$VERSION}"
fi

# ── Preflight ─────────────────────────────────────────────────────────────────
[[ -d "$SCRIPTS_DIR" ]] || { echo "ERROR: scripts dir not found: $SCRIPTS_DIR" >&2; exit 1; }
[[ -d "$CFG" ]]         || { echo "ERROR: config dir not found: $CFG" >&2; exit 1; }
if [[ "$TEST" == "true" ]]; then
  [[ -f "$JSONL" ]] || { echo "ERROR: test JSONL not found: $JSONL" >&2; exit 1; }
else
  [[ -f "$DB" ]]    || { echo "ERROR: SQLite not found: $DB" >&2; exit 1; }
fi
# absolute path of an existing file: every worker runs `cd "$SCRIPTS_DIR"` first
abs_file() {
  echo "$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
}
if [[ -n "$PROV_DB" ]]; then
  [[ -f "$PROV_DB" ]] || { echo "ERROR: prov-db not found: $PROV_DB" >&2; exit 1; }
  PROV_DB=$(abs_file "$PROV_DB")
fi
if [[ -n "$AGENT_LINKS" ]]; then
  [[ -f "$AGENT_LINKS" ]] || { echo "ERROR: agent-links not found: $AGENT_LINKS" >&2; exit 1; }
  AGENT_LINKS=$(abs_file "$AGENT_LINKS")
fi
if [[ -n "$PT_CHO_LINKS" ]]; then
  [[ -f "$PT_CHO_LINKS" ]] || { echo "ERROR: pt-cho-links not found: $PT_CHO_LINKS" >&2; exit 1; }
  PT_CHO_LINKS=$(abs_file "$PT_CHO_LINKS")
fi
if [[ -n "$AGENT_URIS" ]]; then
  [[ -f "$AGENT_URIS" ]] || { echo "ERROR: agent-uris not found: $AGENT_URIS" >&2; exit 1; }
  AGENT_URIS=$(abs_file "$AGENT_URIS")
fi
$PYTHON -c "import duckdb" 2>/dev/null \
  || { echo "ERROR: duckdb not available in Python environment — werk_staging will not be written." >&2
       echo "       Fix: $PYTHON -m pip install duckdb" >&2
       exit 1; }
if [[ -n "$AGENT_LINKS" ]]; then
  # the bare `wait` below ignores worker exit codes: a table this duckdb cannot read would end in "Done"
  if ! err=$($PYTHON -c 'import sys, duckdb; duckdb.connect(sys.argv[1], read_only=True).close()' \
             "$AGENT_LINKS" 2>&1); then
    echo "ERROR: agent-links $AGENT_LINKS cannot be opened read-only by $PYTHON's duckdb:" >&2
    echo "$err" | tail -1 >&2
    echo "       Fix: build the table with the duckdb version of this venv" >&2
    exit 1
  fi
fi
if [[ -n "$AGENT_URIS" ]]; then
  # an open is not enough: any DuckDB file opens (e.g. prov.duckdb next to agent_labels.duckdb)
  if ! out=$($PYTHON -c 'import sys, duckdb
con = duckdb.connect(sys.argv[1], read_only=True)
print(con.execute("SELECT count(*) FROM agent_labels").fetchone()[0])
con.close()' "$AGENT_URIS" 2>&1); then
    echo "ERROR: agent-uris $AGENT_URIS: table agent_labels cannot be read by $PYTHON's duckdb:" >&2
    # duckdb's message is not the last line: a catalog error ends with the query and a ^ pointer
    { echo "$out" | grep -m1 -E 'Error|Exception' || echo "$out" | tail -1; } >&2
    echo "       Fix: pass the agent_labels.duckdb that phase 0 wrote" >&2
    exit 1
  fi
  n_labels=$(echo "$out" | tail -1)
  if ! [[ "$n_labels" =~ ^[0-9]+$ ]] || [[ "$n_labels" -eq 0 ]]; then
    echo "ERROR: agent-uris $AGENT_URIS: table agent_labels is empty (count: $n_labels)" >&2
    echo "       Fix: rerun phase 0 so that it writes the agent label set" >&2
    exit 1
  fi
fi
mkdir -p "$OUT" "$OUT/nq" \
  || { echo "ERROR: cannot create output directory: $OUT" >&2; exit 1; }

# ── Launch workers ─────────────────────────────────────────────────────────────
if [[ "$TEST" == "true" ]]; then
  TOTAL=$(wc -l < "$JSONL")
  CHUNK_DIR=$(mktemp -d "${TMPDIR:-/tmp}/transform-chunks.XXXXXX")   # macOS mktemp ignores TMPDIR without a template
  trap 'rm -rf "$CHUNK_DIR"' EXIT
  LINES_PER_CHUNK=$(( (TOTAL + WORKERS - 1) / WORKERS ))
  split -l "$LINES_PER_CHUNK" "$JSONL" "$CHUNK_DIR/chunk_"

  echo "[$(date '+%F %T')] TEST mode  total=$TOTAL  workers=$WORKERS"
  echo "  JSONL   = $JSONL"
  echo "  OUT     = $OUT"

  WORKER_EXTRA=(); [[ -n "$PROV_DB" ]] && WORKER_EXTRA=(--prov-db "$PROV_DB")
  [[ -n "$AGENT_LINKS" ]]  && WORKER_EXTRA+=(--agent-links "$AGENT_LINKS")
  [[ -n "$PT_CHO_LINKS" ]] && WORKER_EXTRA+=(--pt-cho-links "$PT_CHO_LINKS")
  [[ -n "$AGENT_URIS" ]]   && WORKER_EXTRA+=(--agent-uris "$AGENT_URIS")
  for chunk in "$CHUNK_DIR"/chunk_*; do
    CHUNK_TOTAL=$(wc -l < "$chunk")
    (
      cd "$SCRIPTS_DIR"
      $PYTHON -m transform \
        --jsonl     "$chunk" \
        --outdir    "$OUT/nq" \
        --stats     dispatch \
        --total     "$CHUNK_TOTAL" \
        --alignment "$CFG/lookup_class_prop_alignment.csv" \
        --lido      "$CFG/lido_event_types.csv" \
        --htype     "$CFG/lookup_htype_doco_rico.csv" \
        --mediatype "$CFG/lookup_mediatype_class.csv" \
        --audio     "$CFG/audio_type2class.json" \
        ${WORKER_EXTRA[@]+"${WORKER_EXTRA[@]}"}
    ) &
  done
else
  TOTAL=$(sqlite3 "$DB" "SELECT COUNT(*) FROM objs")
  CHUNK=$(( (TOTAL + WORKERS - 1) / WORKERS ))

  echo "[$(date '+%F %T')] sector=$SECTOR  total=$TOTAL  workers=$WORKERS  chunk=$CHUNK"
  echo "  DB      = $DB"
  echo "  OUT     = $OUT"
  echo "  VERSION = $VERSION"
  [[ -n "$PROV_DB" ]] && echo "  PROV_DB = $PROV_DB"
  [[ -n "$AGENT_LINKS" ]]  && echo "  AGENT_LINKS  = $AGENT_LINKS"
  [[ -n "$PT_CHO_LINKS" ]] && echo "  PT_CHO_LINKS = $PT_CHO_LINKS"
  [[ -n "$AGENT_URIS" ]]   && echo "  AGENT_URIS   = $AGENT_URIS"

  WORKER_EXTRA=(); [[ -n "$PROV_DB" ]] && WORKER_EXTRA=(--prov-db "$PROV_DB")
  [[ -n "$AGENT_LINKS" ]]  && WORKER_EXTRA+=(--agent-links "$AGENT_LINKS")
  [[ -n "$PT_CHO_LINKS" ]] && WORKER_EXTRA+=(--pt-cho-links "$PT_CHO_LINKS")
  [[ -n "$AGENT_URIS" ]]   && WORKER_EXTRA+=(--agent-uris "$AGENT_URIS")
  for i in $(seq 0 $((WORKERS - 1))); do
    OFFSET=$(( i * CHUNK ))
    (
      cd "$SCRIPTS_DIR"
      $PYTHON -m transform \
        --db        "$DB" \
        --offset    "$OFFSET" \
        --limit     "$CHUNK" \
        --outdir    "$OUT/nq" \
        --stats     dispatch \
        --total     "$CHUNK" \
        --alignment "$CFG/lookup_class_prop_alignment.csv" \
        --lido      "$CFG/lido_event_types.csv" \
        --htype     "$CFG/lookup_htype_doco_rico.csv" \
        --mediatype "$CFG/lookup_mediatype_class.csv" \
        --audio     "$CFG/audio_type2class.json" \
        ${WORKER_EXTRA[@]+"${WORKER_EXTRA[@]}"}
    ) &
  done
fi

echo "[$(date '+%F %T')] All $WORKERS workers launched — waiting..."
wait
echo "[$(date '+%F %T')] Workers done"

# ── Merge ──────────────────────────────────────────────────────────────────────
if [[ "$MERGE_ALL" == "true" ]]; then
  echo "[$(date '+%F %T')] Merging shards (stats + werk_staging + .nq)"
  cd "$SCRIPTS_DIR"
  $PYTHON -m transform merge "$OUT/nq" --outdir "$OUT" --stem "$SECTOR"
elif [[ "$MERGE" == "true" ]]; then
  echo "[$(date '+%F %T')] Merging shards (stats + werk_staging only)"
  cd "$SCRIPTS_DIR"
  $PYTHON -m transform merge "$OUT/nq" --outdir "$OUT" --stem "$SECTOR" --skip-nq
else
  echo "[$(date '+%F %T')] Skipping merge (pass --merge or --merge-all)"
fi

echo "[$(date '+%F %T')] Done. Output: $OUT"
