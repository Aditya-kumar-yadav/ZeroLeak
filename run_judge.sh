#!/usr/bin/env bash
set -euo pipefail

echo "=== 1. Running TaskFactory internal test suite ==="
pytest -q

if [ -d "runs/sample" ]; then
  echo "=== 2. Checking Scorecard ==="
  taskfactory scorecard runs/sample
fi

if command -v harbor >/dev/null 2>&1 && [ -d "runs/sample/tasks" ]; then
  echo "=== 3. Running Harbor lint ==="
  harbor lint runs/sample/tasks/*
fi

echo "=== Judge verification complete ==="
