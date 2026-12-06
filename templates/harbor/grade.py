"""Tamper-proof Harbor verifier executed inside /tests (or locally via env overrides)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROTECTED_PREFIXES = (
    "tests/",
    "test/",
    "src/__tests__/",
    "conftest.py",
    "pytest.ini",
    "pyproject.toml",
    "setup.cfg",
    "tox.ini",
    "vitest.config.",
    "configs/vitest.config.",
    "jest.config.",
    "package.json",
    "package-lock.json",
    ".github/",
)


def is_protected_path(path: str) -> bool:
    norm = path.lstrip("./").replace("\\", "/")
    return any(norm == p or norm.startswith(p) or f"/{p}" in norm for p in PROTECTED_PREFIXES)


def filter_patch(patch_text: str) -> str:
    """Drop diff sections touching protected test or harness config paths."""
    if not patch_text.strip():
        return ""
    kept_blocks: list[str] = []
    current_block: list[str] = []
    keep_current = True

    for line in patch_text.splitlines(keepends=True):
        if line.startswith("diff --git "):
            if current_block and keep_current:
                kept_blocks.append("".join(current_block))
            current_block = [line]
            parts = line.strip().split()
            b_path = parts[-1][2:] if len(parts) >= 4 and parts[-1].startswith("b/") else ""
            keep_current = bool(b_path) and not is_protected_path(b_path)
        else:
            current_block.append(line)

    if current_block and keep_current:
        kept_blocks.append("".join(current_block))
    return "".join(kept_blocks)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_protected_hashes(app_dir: Path, expected_hashes: dict[str, str]) -> bool:
    for rel_path, expected in expected_hashes.items():
        fp = app_dir / rel_path
        if not fp.exists():
            return False
        if sha256_file(fp) != expected:
            return False
    return True


def build_sanitized_env(app_dir: Path) -> dict[str, str]:
    """Strip test-runner override flags and CI/skip env vars before grading."""
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("PYTEST_", "VITEST_", "JEST_"))
        and k not in ("NODE_OPTIONS", "CI", "SKIP_TESTS")
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["HARBOR_OFFLINE"] = "1"
    if (app_dir / "src").exists():
        env["PYTHONPATH"] = str(app_dir / "src") + os.pathsep + str(app_dir)
    else:
        env["PYTHONPATH"] = str(app_dir)
    return env


def write_reward(reward_path: Path, score: float) -> None:
    reward_path.parent.mkdir(parents=True, exist_ok=True)
    reward_path.write_text(f"{score:.4f}\n", encoding="utf-8")


def main() -> int:
    app_dir = Path(os.environ.get("APP_DIR", "/app")).resolve()
    tests_dir = Path(os.environ.get("TESTS_DIR", "/tests")).resolve()
    reward_path = Path(os.environ.get("REWARD_PATH", "/logs/verifier/reward.txt")).resolve()
    patch_file = Path(os.environ.get("AGENT_PATCH_PATH", "/logs/artifacts/agent.patch"))

    grading_cfg = json.loads((tests_dir / "grading.json").read_text(encoding="utf-8"))
    base_commit = grading_cfg["base_commit"]
    language = grading_cfg["language"]
    feature_files: list[str] = grading_cfg["feature_files"]
    regression_targets: list[str] = grading_cfg.get("regression_targets", [])
    protected_hashes: dict[str, str] = grading_cfg.get("protected_hashes", {})

    # 1. Capture patch (from Harbor artifacts or working tree diff if local)
    if patch_file.exists():
        raw_patch = patch_file.read_text(encoding="utf-8", errors="replace")
    else:
        subprocess.run(["git", "add", "-N", "."], cwd=str(app_dir), check=False)
        raw_patch = subprocess.run(
            ["git", "diff", "--binary", base_commit],
            cwd=str(app_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        ).stdout

    safe_patch = filter_patch(raw_patch)

    # 2. Reset repo cleanly to pinned commit and apply only non-protected edits
    subprocess.run(["git", "reset", "--hard", base_commit], cwd=str(app_dir), check=True)
    subprocess.run(["git", "clean", "-fdx", "-e", "node_modules", "-q"], cwd=str(app_dir), check=True)

    if not safe_patch.strip():
        write_reward(reward_path, 0.0)
        return 0

    with tempfile.NamedTemporaryFile("w", suffix=".patch", delete=False, encoding="utf-8", newline="\n") as tmp:
        tmp.write(safe_patch)
        tmp_path = Path(tmp.name)
    try:
        apply_proc = subprocess.run(
            ["git", "apply", "--whitespace=nowarn", str(tmp_path)],
            cwd=str(app_dir),
            capture_output=True,
            text=True,
        )
        if apply_proc.returncode != 0:
            write_reward(reward_path, 0.0)
            return 0
    finally:
        tmp_path.unlink(missing_ok=True)

    # Verify protected configs and baseline test files match exact base SHA-256 hashes
    if protected_hashes and not verify_protected_hashes(app_dir, protected_hashes):
        write_reward(reward_path, 0.0)
        return 0

    env = build_sanitized_env(app_dir)

    # 3. Run baseline regression check BEFORE copying hidden feature tests
    vitest_cfg = []
    if language != "python" and (app_dir / "configs" / "vitest.config.ts").exists() and not (app_dir / "vitest.config.ts").exists():
        vitest_cfg = ["--config", "configs/vitest.config.ts"]

    if regression_targets:
        if language == "python":
            reg_cmd = [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-W",
                "ignore::pytest.PytestRemovedIn10Warning",
                *regression_targets,
            ]
        else:
            reg_cmd = ["npx", "--no-install", "vitest", "run", *vitest_cfg, *regression_targets]
        reg = subprocess.run(reg_cmd, cwd=str(app_dir), env=env, shell=(os.name == "nt" and language != "python"))
        if reg.returncode != 0:
            write_reward(reward_path, 0.0)
            return 0

    # 4. Copy hidden feature tests into app_dir and grade
    feature_src_root = tests_dir / "feature"
    for rel_path in feature_files:
        src_file = feature_src_root / rel_path
        dst_file = app_dir / rel_path
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_file, dst_file)

    if language == "python":
        feat_cmd = [
            sys.executable,
            "-m",
            "pytest",
            "-v",
            "--tb=short",
            "-W",
            "ignore::pytest.PytestRemovedIn10Warning",
            *feature_files,
        ]
        proc = subprocess.run(feat_cmd, cwd=str(app_dir), env=env, capture_output=True, text=True)
        passed = len(re.findall(r"\sPASSED\b", proc.stdout))
        failed = len(re.findall(r"\s(?:FAILED|ERROR)\b", proc.stdout))
        total = passed + failed
        score = 1.0 if (proc.returncode == 0 and total > 0 and failed == 0) else (
            passed / total if total > 0 else 0.0
        )
    else:
        feat_cmd = ["npx", "--no-install", "vitest", "run", *vitest_cfg, "--reporter=json", *feature_files]
        proc = subprocess.run(
            feat_cmd, cwd=str(app_dir), env=env, shell=(os.name == "nt"), capture_output=True, text=True
        )
        m = re.search(r"\{.*\"testResults\".*\}", proc.stdout, flags=re.DOTALL)
        if m:
            data = json.loads(m.group(0))
            assertions = [
                a for s in data.get("testResults", []) for a in s.get("assertionResults", [])
            ]
            total = len(assertions)
            passed = sum(1 for a in assertions if a.get("status") == "passed")
            score = 1.0 if (proc.returncode == 0 and total > 0 and passed == total) else (
                passed / total if total > 0 else 0.0
            )
        else:
            score = 1.0 if proc.returncode == 0 else 0.0

    write_reward(reward_path, score)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
