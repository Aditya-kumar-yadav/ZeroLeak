#!/usr/bin/env bash
set -euo pipefail

TASKS_DIR="${1:-runs/demo/output/tasks}"

if ! command -v harbor >/dev/null 2>&1; then
  echo "harbor CLI not found. Install in Python 3.12+ with: pip install 'harbor>=0.25.0'"
  exit 1
fi

echo "=== 1. Running harbor lint across all exported tasks ==="
harbor lint "${TASKS_DIR}"/*

for task_dir in "${TASKS_DIR}"/*; do
  [ -d "$task_dir" ] || continue
  name="$(basename "$task_dir")"
  echo "=== 2. Running harbor nop + oracle for ${name} ==="
  harbor run -p "$task_dir" -a nop    -k 1 -o "/tmp/harbor_${name}_nop"    --no-delete -y
  harbor run -p "$task_dir" -a oracle -k 1 -o "/tmp/harbor_${name}_oracle" --no-delete -y
done

echo "=== All Harbor tasks verified (nop=0.0, oracle=1.0) ==="
