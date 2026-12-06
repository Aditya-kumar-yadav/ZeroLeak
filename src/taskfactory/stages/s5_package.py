"""Stage 5: Package verified task into Harbor v0.25.x layout and run lint checks."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tomllib
from pathlib import Path

from taskfactory.adapters.base import RepoAdapter
from taskfactory.config import PROJECT_ROOT, PROTECTED_TAMPER_PATHS, TEMPLATES_DIR
from taskfactory.models import RepoScan, SynthesizedTask, TaskValidationReport


def _collect_protected_hashes(repo_dir: Path | None) -> dict[str, str]:
    if repo_dir is None or not repo_dir.exists():
        return {}
    hashes: dict[str, str] = {}
    for pat in PROTECTED_TAMPER_PATHS:
        target = repo_dir / pat.rstrip("/")
        if target.is_file():
            hashes[target.relative_to(repo_dir).as_posix()] = hashlib.sha256(target.read_bytes()).hexdigest()
        elif target.is_dir():
            for fp in sorted(target.rglob("*")):
                if fp.is_file():
                    hashes[fp.relative_to(repo_dir).as_posix()] = hashlib.sha256(fp.read_bytes()).hexdigest()
    return hashes


def validate_harbor_package(task_dir: Path) -> tuple[bool, str]:
    """Structural + schema validator for Harbor v0.25.x task directories."""
    required = [
        task_dir / "instruction.md",
        task_dir / "task.toml",
        task_dir / "environment" / "Dockerfile",
        task_dir / "solution" / "solve.sh",
        task_dir / "solution" / "solution.patch",
        task_dir / "tests" / "test.sh",
        task_dir / "tests" / "grade.py",
        task_dir / "tests" / "grading.json",
    ]
    missing = [str(p.relative_to(task_dir)) for p in required if not p.exists()]
    if missing:
        return False, f"Missing required Harbor files: {missing}"

    toml_data = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
    if toml_data.get("schema_version") != "1.4":
        return False, f"Unexpected schema_version: {toml_data.get('schema_version')}"
    meta = toml_data.get("metadata", {})
    commit = str(meta.get("base_commit", ""))
    if len(commit) != 40:
        return False, f"Invalid base_commit SHA length: {commit}"

    for sh_file in (task_dir / "solution" / "solve.sh", task_dir / "tests" / "test.sh"):
        raw = sh_file.read_bytes()
        if b"\r\n" in raw:
            return False, f"CRLF line endings detected in {sh_file.name}"

    harbor_bin = shutil.which("harbor")
    if not harbor_bin:
        local_harbor = PROJECT_ROOT / ".venv_harbor" / ("Scripts/harbor.exe" if shutil.which("cmd") else "bin/harbor")
        if local_harbor.exists():
            harbor_bin = str(local_harbor)

    if harbor_bin:
        proc = subprocess.run([harbor_bin, "lint", str(task_dir)], capture_output=True, text=True)
        if proc.returncode != 0:
            return False, f"harbor lint failed: {proc.stdout}\n{proc.stderr}"
        return True, "harbor lint passed (0 findings)"

    return True, "Harbor v0.25 schema_version=1.4 structural check passed (harbor CLI not on PATH)"


def package_harbor_task(
    task: SynthesizedTask,
    report: TaskValidationReport,
    scan: RepoScan,
    adapter: RepoAdapter,
    out_tasks_dir: Path,
    base_repo_dir: Path | None = None,
) -> Path:
    """Emit standard Harbor task package directory and validate it."""
    prop = task.proposal
    task_id = f"{scan.repo_name.split('/')[-1]}-{prop.slug}"
    task_dir = out_tasks_dir / task_id
    if task_dir.exists():
        shutil.rmtree(task_dir)

    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "solution").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests" / "feature").mkdir(parents=True, exist_ok=True)

    # 1. instruction.md
    (task_dir / "instruction.md").write_text(task.instruction_md, encoding="utf-8", newline="\n")

    # 2. task.toml (Harbor v0.25.x schema_version 1.4)
    files_changed_toml = json.dumps(prop.target_files)
    mut_score = report.mutation.kill_rate if report.mutation else 1.0
    q = json.dumps
    task_toml = (
        f'schema_version = "1.4"\n'
        f"artifacts = []\n\n"
        f"[metadata]\n"
        f"name = {q(task_id)}\n"
        f"title = {q(prop.title)}\n"
        f'category = "feature-development"\n'
        f"repo = {q(scan.repo_name)}\n"
        f"repo_url = {q(scan.repo_url)}\n"
        f"base_ref = {q(scan.base_ref)}\n"
        f"base_commit = {q(scan.base_commit)}\n"
        f"license = {q(scan.license_id)}\n"
        f"language = {q(scan.language.value)}\n"
        f"test_runner = {q(scan.test_runner)}\n"
        f"subsystem = {q(prop.subsystem)}\n"
        f"change_kind = {q(prop.archetype.value)}\n"
        f"difficulty = {q(prop.difficulty.value)}\n"
        f"files_changed = {files_changed_toml}\n"
        f"fail_to_pass_count = {len(task.feature_test_ids)}\n"
        f"pass_to_pass_count = {len(scan.baseline_passed)}\n"
        f"mutation_score = {mut_score}\n"
        f'generator = "taskfactory 0.1.0"\n\n'
        f"[verifier]\n"
        f"timeout_sec = 900.0\n"
        f'environment_mode = "separate"\n\n'
        f"[[verifier.collect]]\n"
        f"command = {q(f'mkdir -p /logs/artifacts && cd /app && git add -A && git diff --cached --binary {scan.base_commit} > /logs/artifacts/agent.patch || : > /logs/artifacts/agent.patch')}\n"
        f"timeout_sec = 120.0\n\n"
        f"[verifier.env]\n\n"
        f"[agent]\n"
        f"timeout_sec = 1800.0\n\n"
        f"[environment]\n"
        f"build_timeout_sec = 1200.0\n"
        f'os = "linux"\n'
        f"mcp_servers = []\n\n"
        f"[environment.env]\n\n"
        f"[solution.env]\n"
    )
    (task_dir / "task.toml").write_text(task_toml, encoding="utf-8", newline="\n")

    # 3. environment/Dockerfile
    dockerfile = adapter.render_dockerfile(scan.repo_url, scan.base_commit)
    (task_dir / "environment" / "Dockerfile").write_text(dockerfile, encoding="utf-8", newline="\n")

    # 4. solution/solve.sh and solution.patch
    (task_dir / "solution" / "solution.patch").write_text(
        task.solution_patch.replace("\r\n", "\n"), encoding="utf-8", newline="\n"
    )
    solve_sh = (
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        "cd /app\n"
        "git apply --whitespace=nowarn /solution/solution.patch\n"
    )
    (task_dir / "solution" / "solve.sh").write_text(solve_sh, encoding="utf-8", newline="\n")

    # 5. tests/test.sh, grade.py, grading.json, and hidden feature tests
    shutil.copy2(TEMPLATES_DIR / "harbor" / "grade.py", task_dir / "tests" / "grade.py")
    test_sh = (
        "#!/bin/bash\n"
        "mkdir -p /logs/verifier\n"
        "python3 /tests/grade.py || echo 0.0 > /logs/verifier/reward.txt\n"
    )
    (task_dir / "tests" / "test.sh").write_text(test_sh, encoding="utf-8", newline="\n")

    feature_rel_paths: list[str] = []
    for tf in task.test_files:
        dst = task_dir / "tests" / "feature" / tf.file_path
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(tf.content.replace("\r\n", "\n"), encoding="utf-8", newline="\n")
        feature_rel_paths.append(tf.file_path)

    grading_cfg = {
        "base_commit": scan.base_commit,
        "language": scan.language.value,
        "feature_files": feature_rel_paths,
        "regression_targets": sorted({t.split("::")[0] for t in scan.baseline_passed}),
        "protected_hashes": _collect_protected_hashes(base_repo_dir),
    }
    (task_dir / "tests" / "grading.json").write_text(
        json.dumps(grading_cfg, indent=2), encoding="utf-8", newline="\n"
    )

    ok, notes = validate_harbor_package(task_dir)
    report.harbor_lint_ok = ok
    report.harbor_lint_notes = notes
    if not ok:
        report.accepted = False
        report.rejection_reason = f"harbor_package_invalid:{notes}"

    return task_dir
