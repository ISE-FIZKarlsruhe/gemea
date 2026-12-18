#!/bin/bash
# test_run_gemea_transform.sh: unit tests for transform/run/run_gemea_transform.sh settings (bats is not
#                              installed, so plain bash)
# Usage:   bash scripts/tests/test_run_gemea_transform.sh
# Inputs:  none; empty sector files in a temp folder
# Outputs: one PASS/FAIL line per test; exit 0 when all pass, 1 otherwise
# Deps:    bash 3.2+
# Assumes: only --print-config, the argument checks and the pre-flight are tested; they run before any
#          prescan or transform, so no Python, DuckDB or sector data is needed
set -uo pipefail

SCRIPT="$(cd "$(dirname "$0")/.." && pwd)/transform/run/run_gemea_transform.sh"
PASSED=0
FAILED=0
TMP="$(mktemp -d "${TMPDIR:-/tmp}/test_run_gemea_transform.XXXXXX")" || { echo "ERROR: cannot create a temp folder"; exit 1; }
trap 'rm -rf "$TMP"' EXIT

check() {
    local name="$1" expected="$2" actual="$3"
    if [[ "$actual" == *"$expected"* ]]; then
        echo "PASS $name"; PASSED=$((PASSED + 1))
    else
        echo "FAIL $name: expected '$expected' in: $actual"; FAILED=$((FAILED + 1))
    fi
}

check_status() {
    local name="$1" expected="$2" actual="$3"
    if [[ "$actual" == "$expected" ]]; then
        echo "PASS $name"; PASSED=$((PASSED + 1))
    else
        echo "FAIL $name: exit $actual, expected $expected"; FAILED=$((FAILED + 1))
    fi
}

# ─── Tests ───────────────────────────────────────────────────────────────────
out="$(env -u SQLITE_DIR -u EXPORT_DIR -u OUT_BASE bash "$SCRIPT" --print-config)"
check "defaults are the server's sqlite folder" "SQLITE_DIR=/data/ddb/data" "$out"
check "default workers total 128" "WORKERS_TOTAL=128" "$out"

out="$(SQLITE_DIR="$TMP/sqlite" EXPORT_DIR="$TMP/export" OUT_BASE="$TMP/out" WORKERS_S2=40 WORKERS_S1=10 \
       bash "$SCRIPT" --print-config)"
check "SQLITE_DIR override" "SQLITE_DIR=$TMP/sqlite" "$out"
check "EXPORT_DIR override" "EXPORT_DIR=$TMP/export" "$out"
check "OUT_BASE override" "OUT_BASE=$TMP/out" "$out"
check "worker overrides" "WORKERS=s1:10 s2:40 s3:1 s4:6 s5:8 s6:9 s7:1" "$out"
check "worker total follows overrides" "WORKERS_TOTAL=75" "$out"

[[ ! -e "$TMP/out" && ! -e "$TMP/export" ]] && r=0 || r=1
check_status "print-config creates no folder" 0 "$r"

WORKERS_S3=0 bash "$SCRIPT" --print-config >/dev/null 2>&1; check_status "zero workers is a usage error" 2 $?
WORKERS_S5=abc bash "$SCRIPT" --print-config >/dev/null 2>&1; check_status "non-numeric workers is a usage error" 2 $?
bash "$SCRIPT" >/dev/null 2>&1; check_status "no mode is a usage error" 2 $?
bash "$SCRIPT" --bogus >/dev/null 2>&1; check_status "unknown flag is a usage error" 2 $?

mkdir -p "$TMP/partial"
for n in 1 2 3 4 5 6; do : > "$TMP/partial/s$n.sqlite"; done
err="$(SQLITE_DIR="$TMP/partial" OUT_BASE="$TMP/out2" EXPORT_DIR="$TMP/export2" bash "$SCRIPT" --new 2>&1)"; status=$?
check_status "missing sector file stops the run" 1 "$status"
check "missing sector file is named" "s7.sqlite not found" "$err"
[[ ! -e "$TMP/out2" ]] && r=0 || r=1
check_status "pre-flight stops before any output folder" 0 "$r"

echo "$PASSED passed, $FAILED failed"
[[ "$FAILED" -eq 0 ]]
