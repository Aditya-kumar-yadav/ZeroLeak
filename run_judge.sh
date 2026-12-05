#!/usr/bin/env bash
set -euo pipefail

echo "=== 1. Running TaskFactory internal test suite ==="
pytest -q

if [ -d "runs/demo/output" ]; then
  echo "=== 2. Cross-Repo Demo Scorecard ==="
  python run.py scorecard runs/demo/output
fi

if [ -d "runs/click_live" ]; then
  echo "=== 3. Live pallets/click Scorecard ==="
  python run.py scorecard runs/click_live
fi

if command -v harbor >/dev/null 2>&1 && [ -d "runs/click_live/tasks" ]; then
  echo "=== 4. Running Harbor lint ==="
  harbor lint runs/click_live/tasks/*
fi

echo "=== Verification complete ==="
