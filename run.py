"""Root 1-command entrypoint supporting `python run.py --offline --demo` across Python + TypeScript."""

from __future__ import annotations

import argparse
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parent / "src"
if _SRC.exists() and str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from rich.console import Console

from taskfactory.adapters import get_adapter
from taskfactory.llm import LLMClient
from taskfactory.models import FunnelStats, Language, TaskValidationReport
from taskfactory.reporting import build_scorecard, print_rich_scorecard, write_reports
from taskfactory.stages.s1_scan import sanitize_candidate_workspace, scan_repository
from taskfactory.stages.s2_plan import plan_proposals
from taskfactory.stages.s3_synthesize import synthesize_task
from taskfactory.stages.s4_validate import validate_task
from taskfactory.stages.s5_package import package_harbor_task
from taskfactory.stages.s6_adversarial import run_adversarial_suite
from taskfactory.stages.s7_spec_gate import run_spec_alignment_gate
from taskfactory.stages.s8_eval import evaluate_discrimination

console = Console()


def _safe_cleanup(out_dir: Path) -> None:
    if not out_dir.exists():
        return
    # Unlink any node_modules junctions first before walking
    for nm in out_dir.rglob("node_modules"):
        if nm.is_dir() or nm.is_symlink():
            try:
                if os.name == "nt":
                    subprocess.run(["cmd", "/c", "rmdir", str(nm)], capture_output=True, check=False)
                else:
                    nm.unlink(missing_ok=True)
            except OSError:
                pass

    def _on_err(func, p, _exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError:
            pass

    shutil.rmtree(out_dir, onerror=_on_err)


def _link_node_modules(src_repo: Path, dst_repo: Path) -> None:
    src_nm = src_repo / "node_modules"
    dst_nm = dst_repo / "node_modules"
    if src_nm.exists() and not dst_nm.exists():
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(dst_nm), str(src_nm)], capture_output=True, check=False)
        else:
            os.symlink(src_nm, dst_nm, target_is_directory=True)


def _ensure_fixture_git(repo_dir: Path, msg: str) -> str:
    if not (repo_dir / ".git").exists():
        subprocess.run(["git", "init", "-q"], cwd=str(repo_dir), check=True)
        subprocess.run(["git", "config", "user.email", "demo@taskfactory.dev"], cwd=str(repo_dir), check=True)
        subprocess.run(["git", "config", "user.name", "Demo"], cwd=str(repo_dir), check=True)
        subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True)
        subprocess.run(["git", "commit", "-q", "-m", msg], cwd=str(repo_dir), check=True)
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=str(repo_dir), capture_output=True, text=True, check=True
    ).stdout.strip()


def run_offline_demo() -> int:
    """Replay full 8-stage pipeline offline across Python + TypeScript with zero API keys."""
    root = Path(__file__).resolve().parent
    demo_root = root / "runs" / "demo"
    py_fixture = demo_root / "fixture_repo"
    ts_fixture = demo_root / "ts_fixture_repo"
    llm_cache = demo_root / "llm_cache"
    out_dir = demo_root / "output"

    if not py_fixture.exists() or not ts_fixture.exists() or not llm_cache.exists():
        console.print("[red]Missing demo fixtures or llm_cache. Run scripts/seed_demo_cache.py first.[/red]")
        return 1

    _safe_cleanup(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if (ts_fixture / "package.json").exists() and not (ts_fixture / "node_modules").exists():
        subprocess.run(["npm", "install", "--silent", "--no-audit", "--no-fund"], cwd=str(ts_fixture), shell=(os.name == "nt"), check=True)

    work_dir = out_dir / "work"
    tasks_dir = out_dir / "tasks"
    llm = LLMClient(backend="replay", cache_dir=llm_cache, model="replay-cached")

    py_sha = _ensure_fixture_git(py_fixture, "initial python toolkit")
    ts_sha = _ensure_fixture_git(ts_fixture, "initial ts validator")

    py_cache_repo = out_dir / "py_cached_repo"
    ts_cache_repo = out_dir / "ts_cached_repo"

    # Pre-clone ts_cache_repo and link node_modules so Vitest runs completely offline
    subprocess.run(["git", "clone", "--quiet", str(ts_fixture), str(ts_cache_repo)], check=True)
    _link_node_modules(ts_fixture, ts_cache_repo)

    targets = [
        ("demo/toolkit", str(py_fixture), py_sha, Language.PYTHON, ("src/toolkit",), ("tests",), py_cache_repo, 3),
        ("demo/ts-validator", str(ts_fixture), ts_sha, Language.TYPESCRIPT, ("src",), ("src/__tests__",), ts_cache_repo, 1),
    ]

    funnel = FunnelStats()
    reports: list[TaskValidationReport] = []
    base_repo_dirs: dict[str, Path] = {}

    for repo_name, repo_url, sha, lang, src_r, tst_r, cache_repo, count in targets:
        console.rule(f"[bold cyan]Stage 1: Scan + PageRank RepoMap ({repo_name} / {lang.value})[/bold cyan]")
        scan = scan_repository(
            repo_name=repo_name,
            repo_url=repo_url,
            base_ref="main",
            base_commit=sha,
            language=lang,
            source_roots=src_r,
            test_roots=tst_r,
            cache_repo_dir=cache_repo,
            work_dir=work_dir,
        )
        sanitize_candidate_workspace(cache_repo)
        base_repo_dirs[repo_name] = cache_repo
        adapter = get_adapter(language=lang, repo_dir=cache_repo)

        proposals, total_raw = plan_proposals(scan, llm, count=count)
        funnel.proposed += total_raw
        funnel.dedup_passed += len(proposals)

        for prop in proposals:
            console.print(f"[cyan]-> [{lang.value}] {prop.slug} ({prop.difficulty.value}, {prop.archetype.value})[/cyan]")
            synth = synthesize_task(prop, cache_repo, scan, adapter, llm, work_dir)
            funnel.synthesized += 1

            rep = validate_task(synth, cache_repo, scan, adapter, work_dir, mutation_threshold=0.85)
            if rep.fail_to_pass_runs >= 3:
                funnel.f2p_passed += 1
            if rep.regression_passed:
                funnel.regression_passed += 1
            if rep.mutation and rep.mutation.kill_rate >= 0.85:
                funnel.mutation_passed += 1

            if rep.accepted:
                task_dir = package_harbor_task(synth, rep, scan, adapter, tasks_dir, base_repo_dir=cache_repo)
                adv = run_adversarial_suite(task_dir, cache_repo, sha, lang, work_dir)
                rep.adversarial = adv
                if all(a.passed_anti_cheat for a in adv):
                    funnel.adversarial_passed += 1
                else:
                    rep.accepted = False
                    rep.rejection_reason = "adversarial_gate_failed"

                spec_rep = run_spec_alignment_gate(
                    task_dir, cache_repo, sha, lang, prop.target_files, llm, work_dir
                )
                rep.spec_alignment = spec_rep
                if spec_rep.aligned:
                    funnel.spec_aligned += 1
                if rep.accepted:
                    funnel.accepted += 1

            reports.append(rep)

    sc = build_scorecard("demo_offline_cross_repo", list(base_repo_dirs.keys()), funnel, reports)
    weak_llm = LLMClient(backend="replay", cache_dir=llm_cache, model="weak-deepseek-flash")
    strong_llm = LLMClient(backend="replay", cache_dir=llm_cache, model="strong-claude-sonnet")
    evaluate_discrimination(sc, tasks_dir, base_repo_dirs, work_dir, weak_llm, strong_llm)
    write_reports(out_dir, sc)

    console.rule("[bold green]Cross-Repo Offline Demo Complete - SCORECARD.md[/bold green]")
    print_rich_scorecard(console, sc)
    console.print(f"[green]Artifacts written to:[/green] {out_dir}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="TaskFactory 1-command runner")
    parser.add_argument("--offline", action="store_true", help="Run strictly from llm_cache with zero network calls")
    parser.add_argument("--demo", action="store_true", help="Run full 8-stage cross-repo offline showcase")
    args, remaining = parser.parse_known_args()

    if args.offline and args.demo:
        return run_offline_demo()

    from taskfactory.cli import app
    sys.argv = ["taskfactory", *remaining]
    app()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
