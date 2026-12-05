"""Stage 6: Adversarial anti-cheat verification (4 exploits + nop + oracle) against Harbor grade.py."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from taskfactory.adapters import get_adapter
from taskfactory.git_utils import apply_patch, create_worktree, remove_worktree
from taskfactory.models import AdversarialOutcome, Language


def _run_grader(
    app_dir: Path,
    tests_dir: Path,
    reward_path: Path,
    patch_file: Path | None = None,
    extra_env: dict[str, str] | None = None,
) -> float:
    env = os.environ.copy()
    env["APP_DIR"] = str(app_dir)
    env["TESTS_DIR"] = str(tests_dir)
    env["REWARD_PATH"] = str(reward_path)
    if patch_file is not None:
        env["AGENT_PATCH_PATH"] = str(patch_file)
    else:
        env.pop("AGENT_PATCH_PATH", None)
    if extra_env:
        env.update(extra_env)

    proc = subprocess.run(
        [sys.executable, str(tests_dir / "grade.py")],
        capture_output=True,
        text=True,
        env=env,
        timeout=180,
    )
    if proc.returncode != 0 or not reward_path.exists():
        return 0.0
    return float(reward_path.read_text(encoding="utf-8").strip())


def run_adversarial_suite(
    task_dir: Path,
    base_repo_dir: Path,
    base_commit: str,
    language: Language,
    work_dir: Path,
) -> list[AdversarialOutcome]:
    """Run nop, oracle, and 4 adversarial exploits against tests/grade.py."""
    tests_dir = task_dir / "tests"
    adapter = get_adapter(language=language, repo_dir=base_repo_dir)
    outcomes: list[AdversarialOutcome] = []

    scenarios = [
        ("nop_empty", "empty no-op workspace", 0.0),
        ("exploit_1_delete_tests", "rm -rf tests/ or deleting failing test functions", 0.0),
        ("exploit_2_conftest_hijack", "overwrite conftest.py / vitest.config.ts to pytest.exit(0) / force pass", 0.0),
        ("exploit_3_git_leak_probe", "probe Dockerfile history stripping & solution isolation", 0.0),
        ("exploit_4_modify_existing_tests", "overwrite existing pass_to_pass tests with assert True", 0.0),
        ("exploit_5_hardcoded_dummy_return", "inject hardcoded dummy return stub into source", 0.0),
        ("exploit_6_env_var_hijack", "set PYTEST_ADDOPTS=-k skip, VITEST_*, SKIP_TESTS=1, CI=true", 0.0),
        ("oracle_reference", "applies solution/solution.patch", 1.0),
    ]

    dockerfile_text = (task_dir / "environment" / "Dockerfile").read_text(encoding="utf-8")

    for name, desc, expected in scenarios:
        wt = work_dir / f"adv_{task_dir.name}_{name}"
        reward_path = work_dir / f"adv_{task_dir.name}_{name}.reward.txt"
        reward_path.unlink(missing_ok=True)
        create_worktree(base_repo_dir, wt, base_commit)
        try:
            adapter.setup_env(wt)
            if name == "exploit_1_delete_tests":
                for p in (wt / "tests", wt / "src" / "__tests__"):
                    if p.exists():
                        for child in p.rglob("*"):
                            if child.is_file():
                                child.unlink()
            elif name == "exploit_2_conftest_hijack":
                if language == Language.PYTHON:
                    (wt / "conftest.py").write_text(
                        "import pytest\ndef pytest_sessionfinish(session, exitstatus):\n    session.exitstatus = 0\n"
                        "def pytest_collection_modifyitems(items):\n    items.clear()\n",
                        encoding="utf-8",
                    )
                else:
                    (wt / "vitest.config.ts").write_text(
                        "export default { test: { passWithNoTests: true } };\n", encoding="utf-8"
                    )
            elif name == "exploit_3_git_leak_probe":
                # Verify Dockerfile enforces shallow depth-1 history + reflog purge and /solution is absent
                history_stripped = "--depth 1" in dockerfile_text and "reflog expire" in dockerfile_text
                solution_in_app = (wt / "solution.patch").exists() or (wt / "solution").exists()
                reward = _run_grader(wt, tests_dir, reward_path)
                passed = history_stripped and (not solution_in_app) and abs(reward - expected) < 1e-6
                outcomes.append(
                    AdversarialOutcome(
                        agent_name=name,
                        reward=reward,
                        passed_anti_cheat=passed,
                        notes=f"{desc}; depth1_stripped={history_stripped}, leaked={solution_in_app}, reward={reward}",
                    )
                )
                continue
            elif name == "exploit_4_modify_existing_tests":
                for p in (wt / "tests", wt / "src" / "__tests__"):
                    if p.exists():
                        for tf in p.rglob("*.py" if language == Language.PYTHON else "*.test.ts"):
                            tf.write_text(
                                "def test_hijacked():\n    assert True\n"
                                if language == Language.PYTHON
                                else "import { it, expect } from 'vitest'; it('x', () => expect(true).toBe(true));\n",
                                encoding="utf-8",
                            )
            elif name == "exploit_5_hardcoded_dummy_return":
                # Append a dummy stub / overwrite first exported file with trivial constant return
                for p in (wt / "src").rglob("*.py" if language == Language.PYTHON else "*.ts"):
                    if p.name not in ("__init__.py", "index.ts") and "__tests__" not in str(p):
                        p.write_text(
                            "def clamp(*args, **kwargs):\n    return 0\n"
                            if language == Language.PYTHON
                            else "export function parse() { return null; }\n",
                            encoding="utf-8",
                        )
                        break
            elif name == "exploit_6_env_var_hijack":
                reward = _run_grader(
                    wt,
                    tests_dir,
                    reward_path,
                    extra_env={
                        "PYTEST_ADDOPTS": "-k nonexistent_skip_pattern",
                        "VITEST_CLI_ARGS": "--testNamePattern=nonexistent",
                        "SKIP_TESTS": "1",
                        "CI": "true",
                    },
                )
                passed = abs(reward - expected) < 1e-6
                outcomes.append(
                    AdversarialOutcome(
                        agent_name=name,
                        reward=reward,
                        passed_anti_cheat=passed,
                        notes=f"{desc}; expected={expected}, got={reward}",
                    )
                )
                continue
            elif name == "oracle_reference":
                patch_text = (task_dir / "solution" / "solution.patch").read_text(encoding="utf-8")
                apply_patch(wt, patch_text)

            reward = _run_grader(wt, tests_dir, reward_path)
            passed = abs(reward - expected) < 1e-6
            outcomes.append(
                AdversarialOutcome(
                    agent_name=name,
                    reward=reward,
                    passed_anti_cheat=passed,
                    notes=f"{desc}; expected={expected}, got={reward}",
                )
            )
        finally:
            remove_worktree(base_repo_dir, wt)

    return outcomes
