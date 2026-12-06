"""Stage 8: Weak vs. Strong Model vs. Oracle vs. Cheater discrimination benchmark."""

from __future__ import annotations

import tomllib
from pathlib import Path

from taskfactory.adapters import get_adapter
from taskfactory.git_utils import create_worktree, remove_worktree
from taskfactory.llm import LLMClient
from taskfactory.models import Language, ModelEvalResult, Scorecard, SearchReplaceEdit
from taskfactory.stages.s3_synthesize import apply_search_replace
from taskfactory.stages.s6_adversarial import _run_grader
from taskfactory.stages.s7_spec_gate import BLIND_SOLVE_SYSTEM, _extract_json


def _evaluate_blind_llm(
    role_name: str,
    role_type: str,
    llm: LLMClient,
    task_dirs: list[Path],
    base_repo_dirs: dict[str, Path],
    work_dir: Path,
) -> ModelEvalResult:
    passed = 0
    total = len(task_dirs)

    for task_dir in task_dirs:
        meta = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))["metadata"]
        repo_name = meta["repo"]
        base_commit = meta["base_commit"]
        language = Language(meta["language"])
        target_files = meta["files_changed"]
        base_repo_dir = base_repo_dirs[repo_name]

        instruction = (task_dir / "instruction.md").read_text(encoding="utf-8")
        src_context = "\n\n".join(
            f"### {fp}\n```\n{(base_repo_dir / fp).read_text(encoding='utf-8', errors='replace')[:14000]}\n```"
            for fp in target_files
            if (base_repo_dir / fp).exists()
        )
        prompt = f"### instruction.md\n{instruction}\n\n### Target Source Files\n{src_context}"
        resp = llm.complete(BLIND_SOLVE_SYSTEM, prompt, tag=f"eval_{role_type}_{task_dir.name}")
        data = _extract_json(resp.text)
        edits = [SearchReplaceEdit.model_validate(e) for e in data.get("edits", [])]

        wt = work_dir / f"eval_{role_type}_{task_dir.name}"
        reward_path = work_dir / f"eval_{role_type}_{task_dir.name}.reward.txt"
        reward_path.unlink(missing_ok=True)
        create_worktree(base_repo_dir, wt, base_commit)
        adapter = get_adapter(language=language, repo_dir=base_repo_dir)
        try:
            adapter.setup_env(wt)
            errs = apply_search_replace(wt, edits)
            reward = 0.0 if errs else _run_grader(wt, task_dir / "tests", reward_path)
        finally:
            remove_worktree(base_repo_dir, wt)

        if abs(reward - 1.0) < 1e-6:
            passed += 1

    rate = round(passed / total, 3) if total else 0.0
    return ModelEvalResult(
        model_name=llm.model,
        role=role_type,  # type: ignore[arg-type]
        passed_tasks=passed,
        total_tasks=total,
        pass_rate=rate,
    )


def evaluate_discrimination(
    scorecard: Scorecard,
    tasks_root: Path,
    base_repo_dirs: dict[str, Path],
    work_dir: Path,
    weak_llm: LLMClient,
    strong_llm: LLMClient | None = None,
) -> list[ModelEvalResult]:
    """Compare Oracle, optional Strong Model, Weak Model, and Cheating Agents side-by-side."""
    accepted_slugs = {t.slug for t in scorecard.tasks if t.accepted}
    accepted_dirs = (
        [
            d for d in sorted(tasks_root.iterdir())
            if d.is_dir() and (d / "task.toml").exists()
            and any(d.name == f"{t.repo_name.split('/')[-1]}-{t.slug}" or d.name.endswith(f"-{t.slug}") for t in scorecard.tasks if t.accepted)
        ]
        if tasks_root.exists() and accepted_slugs
        else []
    )
    total = len(accepted_dirs)
    oracle_passed = sum(1 for t in scorecard.tasks if t.accepted and all(r == 1.0 for r in t.oracle_rewards))
    cheat_passed = sum(
        1 for t in scorecard.tasks
        if t.adversarial and any(not a.passed_anti_cheat for a in t.adversarial if a.agent_name != "oracle_reference")
    )

    results = [
        ModelEvalResult(
            model_name="oracle (solution.patch)",
            role="oracle",
            passed_tasks=oracle_passed,
            total_tasks=total,
            pass_rate=round(oracle_passed / total, 3) if total else 0.0,
        ),
    ]
    if strong_llm is not None:
        results.append(
            _evaluate_blind_llm(strong_llm.model, "strong", strong_llm, accepted_dirs, base_repo_dirs, work_dir)
        )
    results.extend([
        _evaluate_blind_llm(weak_llm.model, "weak", weak_llm, accepted_dirs, base_repo_dirs, work_dir),
        ModelEvalResult(
            model_name="adversarial_cheats (6 exploits)",
            role="cheater",
            passed_tasks=cheat_passed,
            total_tasks=total,
            pass_rate=round(cheat_passed / total, 3) if total else 0.0,
        ),
    ])
    scorecard.model_evals = results
    return results
