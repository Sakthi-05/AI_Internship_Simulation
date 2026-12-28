#!/usr/bin/env bash
set -u
ROOT="C:/Sakthi Mageswari V/Major_Project/AI_Internship_Simulation_Final"
BASE="$ROOT/.p005-live-tracks-20261227"
ENVV=(
  "DATABASE_URL=postgresql+psycopg://phase16@127.0.0.1:55472/aiwse_phase16_test"
  "PHASE16_TEST_DATABASE_URL=postgresql+psycopg://phase16@127.0.0.1:55472/aiwse_phase16_test"
  "P005_LIVE_APPROVED=1"
  "PYTHONPATH=$ROOT/backend"
)
for role in backend_developer full_stack_developer data_analyst mobile_app_developer; do
  dir="$BASE/$role"
  rm -f "$dir/journal.jsonl" "$dir/evidence.json" "$dir/run.log"
  passed=0
  for attempt in 1 2 3; do
    echo "START $role attempt=$attempt $(date +%H:%M:%S)"
    env "${ENVV[@]}" P005_LIVE_ROLE="$role" P005_LIVE_OUTPUT="$dir" \
      "$ROOT/.venv/Scripts/python.exe" -B -m pytest -p no:cacheprovider -q -s "$ROOT/backend/tests/p005_live_check.py" \
      > "$dir/run.log" 2>&1
    code=$?
    if [ "$code" -eq 0 ]; then
      echo "PASS $role attempt=$attempt $(date +%H:%M:%S)"
      grep -E "live_passed" "$dir/run.log" | tail -1
      passed=1
      break
    fi
    echo "FAIL $role attempt=$attempt code=$code $(date +%H:%M:%S)"
    grep -E "LIVE P0-05 STOPPED|FAILED|AssertionError" "$dir/run.log" | tail -2
    mkdir -p "$dir/failed_attempt_$attempt"
    for f in journal.jsonl evidence.json run.log; do
      [ -f "$dir/$f" ] && mv "$dir/$f" "$dir/failed_attempt_$attempt/"
    done
    if [ "$attempt" -lt 3 ]; then sleep 60; fi
  done
  if [ "$passed" -ne 1 ]; then
    echo "STOP $role failed after 3 attempts"
    exit 1
  fi
  sleep 30
done
echo "ALL_TRACKS_DONE"
