"""Stage 1: Clone repository at pinned commit, parse AST subsystems, and run 2x baseline."""

from __future__ import annotations

from pathlib import Path

from taskfactory.adapters import get_adapter
from taskfactory.config import RepoPreset
from taskfactory.git_utils import create_worktree, ensure_cloned, head_commit, remove_worktree
from taskfactory.models import Language, RepoScan
from taskfactory.repomap import rank_subsystems_pagerank


def sanitize_candidate_workspace(work_dir: Path, hidden_test_paths: list[str] | None = None) -> dict[str, bool]:
    """Ensure candidate workspace contains no solution patches, hidden tests, or full git reflogs."""
    for leak_name in ("solution.patch", "solution", ".git/logs"):
        target = work_dir / leak_name
        if target.is_file():
            target.unlink(missing_ok=True)
        elif target.is_dir():
            import shutil
            shutil.rmtree(target, ignore_errors=True)
    for rel in hidden_test_paths or ():
        (work_dir / rel).unlink(missing_ok=True)
    return {
        "solution_absent": not (work_dir / "solution.patch").exists() and not (work_dir / "solution").exists(),
        "reflog_absent": not (work_dir / ".git" / "logs").exists(),
    }


def scan_repository(
    *,
    repo_name: str,
    repo_url: str,
    base_ref: str,
    base_commit: str | None,
    language: Language,
    license_id: str = "MIT",
    source_roots: tuple[str, ...] | None = None,
    test_roots: tuple[str, ...] | None = None,
    cache_repo_dir: Path,
    work_dir: Path,
    skip_baseline: bool = False,
) -> RepoScan:
    ensure_cloned(repo_url, cache_repo_dir, base_commit)
    resolved_commit = base_commit or head_commit(cache_repo_dir)
    adapter = get_adapter(language=language, repo_dir=cache_repo_dir)

    subsystems = adapter.extract_subsystems(
        cache_repo_dir,
        source_roots=source_roots,
        test_roots=test_roots,
    )
    subsystems = rank_subsystems_pagerank(cache_repo_dir, subsystems)

    baseline_passed: list[str] = []
    flaky_dropped: list[str] = []
    baseline_total = 0

    if not skip_baseline:
        wt = work_dir / "baseline_wt"
        create_worktree(cache_repo_dir, wt, resolved_commit)
        try:
            adapter.setup_env(wt)
            run1 = adapter.run_tests(wt, timeout_sec=180)
            run2 = adapter.run_tests(wt, timeout_sec=180)
            set1 = set(run1.passed_ids)
            set2 = set(run2.passed_ids)
            if set1 or set2:
                stable = sorted(set1 & set2)
                flaky = sorted((set1 ^ set2) | set(run1.failed_ids) | set(run2.failed_ids))
                baseline_passed = stable
                flaky_dropped = flaky
                baseline_total = max(run1.total, run2.total)
            else:
                baseline_total = max(run1.total, run2.total)
        finally:
            remove_worktree(cache_repo_dir, wt)

    return RepoScan(
        repo_name=repo_name,
        repo_url=repo_url,
        language=language,
        test_runner=adapter.test_runner,
        base_ref=base_ref,
        base_commit=resolved_commit,
        license_id=license_id,
        subsystems=subsystems,
        baseline_passed=baseline_passed,
        flaky_dropped=flaky_dropped,
        baseline_total=baseline_total,
    )


def scan_from_preset(
    preset: RepoPreset,
    cache_repo_dir: Path,
    work_dir: Path,
    skip_baseline: bool = False,
) -> RepoScan:
    return scan_repository(
        repo_name=preset.name,
        repo_url=preset.repo_url,
        base_ref=preset.base_ref,
        base_commit=preset.base_commit,
        language=preset.language,
        license_id=preset.license_id,
        source_roots=preset.source_roots,
        test_roots=preset.test_roots,
        cache_repo_dir=cache_repo_dir,
        work_dir=work_dir,
        skip_baseline=skip_baseline,
    )
