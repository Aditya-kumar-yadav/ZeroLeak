"""Stage 4: Multi-gate validation (F2P 3x, regression guard, AST mutation testing)."""

from __future__ import annotations

from pathlib import Path

from taskfactory.adapters.base import RepoAdapter
from taskfactory.config import DEFAULT_F2P_STABILITY_RUNS, DEFAULT_MUTATION_THRESHOLD, DIFF_BUDGETS, PROTECTED_TAMPER_PATHS
from taskfactory.git_utils import apply_patch, create_worktree, measure_patch_stats, parse_touched_lines, remove_worktree
from taskfactory.models import (
    MutantOutcome,
    MutationReport,
    RepoScan,
    SynthesizedTask,
    TaskValidationReport,
)


def _write_feature_tests(work_dir: Path, task: SynthesizedTask) -> list[str]:
    paths: list[str] = []
    for tf in task.test_files:
        dest = work_dir / tf.file_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(tf.content.replace("\r\n", "\n"), encoding="utf-8", newline="\n")
        paths.append(tf.file_path)
    return paths


def validate_task(
    task: SynthesizedTask,
    base_repo_dir: Path,
    scan: RepoScan,
    adapter: RepoAdapter,
    work_dir: Path,
    *,
    f2p_runs: int = DEFAULT_F2P_STABILITY_RUNS,
    mutation_threshold: float = DEFAULT_MUTATION_THRESHOLD,
    run_regression: bool = True,
) -> TaskValidationReport:
    """Execute Gates 1-4 on a synthesized task."""
    prop = task.proposal
    report = TaskValidationReport(
        slug=prop.slug,
        repo_name=scan.repo_name,
        language=scan.language,
        archetype=prop.archetype,
        difficulty=prop.difficulty,
    )

    # Gate 0: Diff Locality & Patch Minimality Gate
    p_stats = measure_patch_stats(task.solution_patch, PROTECTED_TAMPER_PATHS)
    report.files_changed = p_stats.files_touched
    report.loc_changed = p_stats.total_loc
    max_files, max_loc = DIFF_BUDGETS[prop.difficulty.value]
    if p_stats.touches_protected:
        report.rejection_reason = "patch_touches_protected_test_or_config"
        return report
    if p_stats.files_touched == 0 or p_stats.files_touched > max_files or p_stats.total_loc > max_loc:
        report.rejection_reason = (
            f"patch_budget_exceeded:{p_stats.files_touched}f/{p_stats.total_loc}L>"
            f"{max_files}f/{max_loc}L"
        )
        return report
    report.diff_locality_ok = True

    # Gate 1: Fail on base commit (nop must score 0.0 across f2p_runs)
    nop_wt = work_dir / f"val_nop_{prop.slug}"
    create_worktree(base_repo_dir, nop_wt, scan.base_commit)
    try:
        adapter.setup_env(nop_wt)
        test_paths = _write_feature_tests(nop_wt, task)
        nop_failed_all = True
        for _ in range(f2p_runs):
            res = adapter.run_tests(nop_wt, test_targets=test_paths, timeout_sec=120)
            if res.passed:
                nop_failed_all = False
                break
        if not nop_failed_all:
            report.nop_reward = 1.0
            report.rejection_reason = "fail_to_pass_leaked_on_base"
            return report
        report.nop_reward = 0.0
    finally:
        remove_worktree(base_repo_dir, nop_wt)

    # Gate 2 & 3: Pass on oracle patch (3x) + Full baseline regression check
    oracle_wt = work_dir / f"val_oracle_{prop.slug}"
    create_worktree(base_repo_dir, oracle_wt, scan.base_commit)
    try:
        adapter.setup_env(oracle_wt)
        apply_patch(oracle_wt, task.solution_patch)
        test_paths = _write_feature_tests(oracle_wt, task)

        oracle_rewards: list[float] = []
        for _ in range(f2p_runs):
            res = adapter.run_tests(oracle_wt, test_targets=test_paths, timeout_sec=120)
            reward = 1.0 if res.passed else (
                round(res.passed_count / max(res.total, 1), 3) if res.total else 0.0
            )
            oracle_rewards.append(reward)

        report.oracle_rewards = oracle_rewards
        report.fail_to_pass_runs = sum(1 for r in oracle_rewards if r == 1.0)
        if report.fail_to_pass_runs < f2p_runs:
            report.rejection_reason = f"oracle_unstable_or_failed:{oracle_rewards}"
            return report

        if run_regression and scan.baseline_total > 0:
            # Remove newly added feature tests before running baseline regression suite
            for tp in test_paths:
                (oracle_wt / tp).unlink(missing_ok=True)
            reg_res = adapter.run_tests(oracle_wt, timeout_sec=180)
            if scan.baseline_passed:
                broken = set(scan.baseline_passed) - set(reg_res.passed_ids)
                report.regression_passed = len(broken) == 0
            else:
                report.regression_passed = reg_res.passed
            if not report.regression_passed:
                report.rejection_reason = "baseline_regression_failed"
                return report
        else:
            report.regression_passed = True

        # Gate 4: Scoped AST Mutation Testing on touched lines
        touched = parse_touched_lines(task.solution_patch)
        mutants = adapter.generate_mutants(oracle_wt, touched)
        # Re-add feature tests for mutation execution
        _write_feature_tests(oracle_wt, task)

        outcomes: list[MutantOutcome] = []
        killed = 0
        survived = 0
        for mut in mutants:
            target_file = oracle_wt / mut.file_path
            original_content = target_file.read_text(encoding="utf-8", errors="replace")
            try:
                target_file.write_text(mut.mutated_content, encoding="utf-8", newline="\n")
                m_res = adapter.run_tests(oracle_wt, test_targets=test_paths, timeout_sec=60)
                if not m_res.passed:
                    killed += 1
                    status = "killed"
                    killer = m_res.failed_ids[0] if m_res.failed_ids else "exit_nonzero"
                else:
                    survived += 1
                    status = "survived"
                    killer = None
                outcomes.append(
                    MutantOutcome(
                        mutant_id=mut.mutant_id,
                        file_path=mut.file_path,
                        line=mut.line,
                        operator=mut.operator,
                        description=mut.description,
                        status=status,
                        killed_by=killer,
                    )
                )
            finally:
                target_file.write_text(original_content, encoding="utf-8", newline="\n")

        total_mut = len(outcomes)
        kill_rate = round(killed / total_mut, 3) if total_mut > 0 else 1.0
        report.mutation = MutationReport(
            total_mutants=total_mut,
            killed=killed,
            survived=survived,
            kill_rate=kill_rate,
            outcomes=outcomes,
        )
        if total_mut > 0 and kill_rate < mutation_threshold:
            report.rejection_reason = f"mutation_kill_rate_below_threshold:{kill_rate}<{mutation_threshold}"
            return report

    finally:
        remove_worktree(base_repo_dir, oracle_wt)

    report.accepted = True
    return report
