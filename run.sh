#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

MODE="full"
for arg in "$@"; do
  case "$arg" in
    --skip-data)    MODE="skip-data" ;;
    --refresh-data) MODE="refresh-data" ;;
    --report-only)  MODE="report-only" ;;
    -h|--help)
      cat <<'EOF'
Usage: ./run.sh [OPTION]

Reproduce the pizzlies vs pandas benchmark suite end to end.

Options:
  (none)          Create .venv if needed, verify data/taxi_*.csv against
                  data/MANIFEST.sha256 (unpacking bundled data/taxi_500k.csv.xz
                  offline if slices are not yet on disk), run all 4 benchmarks,
                  and update reports.
  --skip-data     Skip dataset verification/unpacking (use existing data/*.csv).
  --refresh-data  Re-download 500k rows from Chicago Socrata and rebuild both
                  data/taxi_500k.csv.xz and data/MANIFEST.sha256.
  --report-only   Regenerate summary.json, bench/report.md, SVG charts, and README.md
                  from existing bench/results_*.csv.
  -h, --help      Show this help message.

Override Python binary with PYTHON=/path/to/python3.11 ./run.sh
EOF
      exit 0
      ;;
    *)
      echo "Unknown option: $arg (try ./run.sh --help)" >&2
      exit 1
      ;;
  esac
done

START_TS=$SECONDS
step() { printf "\n==> [%ds] %s\n" "$((SECONDS - START_TS))" "$1"; }

# 1. Virtual environment setup
VENV_PY="$ROOT/.venv/bin/python"
if [[ ! -x "$VENV_PY" ]]; then
  if [[ -n "${PYTHON:-}" ]]; then
    SYS_PY="$PYTHON"
  elif command -v python3.11 >/dev/null 2>&1; then
    SYS_PY="python3.11"
  elif command -v python3 >/dev/null 2>&1; then
    SYS_PY="python3"
  else
    echo "Error: python3.11 or python3 not found on PATH." >&2
    exit 1
  fi
  step "Creating .venv with $SYS_PY and installing requirements.txt"
  "$SYS_PY" -m venv "$ROOT/.venv"
  "$ROOT/.venv/bin/pip" install --upgrade pip -q
  "$ROOT/.venv/bin/pip" install -r "$ROOT/requirements.txt"
else
  step "Using existing virtualenv at .venv ($("$VENV_PY" -V))"
fi

if [[ "$MODE" == "report-only" ]]; then
  step "Regenerating reports and SVG charts from bench/results_*.csv"
  "$VENV_PY" bench/make_report.py
  exit 0
fi

# 2. Dataset verification / offline unpack / refresh
if [[ "$MODE" == "refresh-data" ]]; then
  step "Refreshing 500k Chicago Taxi dataset from Socrata and updating archive + MANIFEST.sha256"
  "$VENV_PY" bench/fetch_data.py --update-manifest
elif [[ "$MODE" == "skip-data" ]]; then
  step "Skipping dataset verification (--skip-data)"
else
  step "Checking data/*.csv against data/MANIFEST.sha256"
  if ! "$VENV_PY" bench/fetch_data.py --check; then
    step "Unpacking bundled data/taxi_500k.csv.xz, cutting 14 slices, and verifying SHA-256"
    "$VENV_PY" bench/fetch_data.py
  fi
fi

# 3. Benchmark execution
step "1/5 Running in-process timings (bench/avg_miles_per_day.py)"
"$VENV_PY" bench/avg_miles_per_day.py

step "2/5 Running fresh-process & break-even timings (bench/run_e2e.py)"
"$VENV_PY" bench/run_e2e.py

step "3/5 Running fresh-process memory measurements (bench/run_memory.py)"
"$VENV_PY" bench/run_memory.py

step "4/5 Profiling pizzlies CSV reader steps (bench/profile_read.py)"
"$VENV_PY" bench/profile_read.py

step "5/5 Building summary.json, SVG charts, bench/report.md, and README.md (bench/make_report.py)"
"$VENV_PY" bench/make_report.py

printf "\nDone in %ds. Run 'git diff bench/' to compare against committed baseline results.\n" "$((SECONDS - START_TS))"
