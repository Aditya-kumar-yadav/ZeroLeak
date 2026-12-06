"""Typer CLI entrypoint for TaskFactory."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from taskfactory.adapters import get_adapter
from taskfactory.config import DEFAULT_MUTATION_THRESHOLD, REPO_PRESETS
from taskfactory.llm import BackendType, LLMClient
from taskfactory.models import FunnelStats, Language, RepoScan, TaskValidationReport
from taskfactory.reporting import build_scorecard, print_rich_scorecard, render_scorecard_markdown, write_reports
from taskfactory.stages.s1_scan import scan_from_preset, scan_repository
from taskfactory.stages.s2_plan import plan_proposals
from taskfactory.stages.s3_synthesize import strengthen_tests_for_mutants, synthesize_task
from taskfactory.stages.s4_validate import validate_task
from taskfactory.stages.s5_package import package_harbor_task
from taskfactory.stages.s6_adversarial import run_adversarial_suite
from taskfactory.stages.s7_spec_gate import run_spec_alignment_gate
from taskfactory.stages.s8_eval import evaluate_discrimination

app = typer.Typer(help="Repo-agnostic, multi-gate Coding Task Factory for Harbor v0.25.x.")
console = Console()


def _resolve_repo(
    repo: str,
    repo_url: Optional[str],
    ref: Optional[str],
    commit: Optional[str],
    language: Optional[Language],
) -> tuple[str, str, str, str | None, Language, str, tuple[str, ...] | None, tuple[str, ...] | None]:
    if repo in REPO_PRESETS:
        p = REPO_PRESETS[repo]
        return (
            p.name,
            repo_url or p.repo_url,
            ref or p.base_ref,
            commit or p.base_commit,
            language or p.language,
            p.license_id,
            p.source_roots,
            p.test_roots,
        )
    if not repo_url or not language:
        raise typer.BadParameter("Custom --repo requires --repo-url and --language.")
    return (repo, repo_url, ref or "main", commit, language, "MIT", None, None)


@app.command()
def scan(
    repo: str = typer.Option("click", help="Preset name ('click', 'zod') or owner/name"),
    repo_url: Optional[str] = typer.Option(None),
    ref: Optional[str] = typer.Option(None),
    commit: Optional[str] = typer.Option(None),
    language: Optional[Language] = typer.Option(None),
    out: Path = typer.Option(Path("runs/scan")),
    skip_baseline: bool = typer.Option(False),
) -> None:
    """Clone repository, parse AST subsystems, and run 2x baseline stability check."""
    name, url, r_ref, sha, lang, lic, src_r, tst_r = _resolve_repo(repo, repo_url, ref, commit, language)
    cache_repo_dir = Path("target_repos") / name.replace("/", "__")
    res = scan_repository(
        repo_name=name,
        repo_url=url,
        base_ref=r_ref,
        base_commit=sha,
        language=lang,
        license_id=lic,
        source_roots=src_r,
        test_roots=tst_r,
        cache_repo_dir=cache_repo_dir,
        work_dir=out / "work",
        skip_baseline=skip_baseline,
    )
    out.mkdir(parents=True, exist_ok=True)
    (out / "scan.json").write_text(res.model_dump_json(indent=2), encoding="utf-8")
    console.print(f"[green]Scanned {res.repo_name}[/green]: {len(res.subsystems)} subsystems, {len(res.baseline_passed)} stable baseline tests.")


@app.command()
def run(
    repo: str = typer.Option("click", help="Preset ('click', 'zod') or custom owner/name"),
    repo_url: Optional[str] = typer.Option(None),
    ref: Optional[str] = typer.Option(None),
    commit: Optional[str] = typer.Option(None),
    language: Optional[Language] = typer.Option(None),
    tasks: int = typer.Option(3, help="Target number of ACCEPTED tasks"),
    candidates: Optional[int] = typer.Option(None, help="Max candidate proposals to generate (defaults to tasks)"),
    backend: str = typer.Option("replay", help="replay | manual | anthropic | openai"),
    model: Optional[str] = typer.Option(None),
    cache_dir: Optional[Path] = typer.Option(None),
    out: Path = typer.Option(Path("runs/latest")),
    skip_baseline: bool = typer.Option(False, help="Skip slow full-repo baseline suite (for fast prototyping)"),
    run_spec_gate: bool = typer.Option(False, help="Also execute Gate 6 blind cross-model alignment"),
    mutation_threshold: float = typer.Option(DEFAULT_MUTATION_THRESHOLD),
) -> None:
    """Run full Coding Task Factory pipeline (scan -> plan -> synthesize -> validate -> package -> adversarial)."""
    name, url, r_ref, sha, lang, lic, src_r, tst_r = _resolve_repo(repo, repo_url, ref, commit, language)
    out.mkdir(parents=True, exist_ok=True)
    cache_repo_dir = Path("target_repos") / name.replace("/", "__")
    work_dir = out / "work"
    tasks_out_dir = out / "tasks"
    if tasks_out_dir.exists():
        import shutil
        shutil.rmtree(tasks_out_dir, ignore_errors=True)
    llm_cache = cache_dir or (out / "llm_cache")

    llm = LLMClient(backend=backend, cache_dir=llm_cache, model=model)  # type: ignore[arg-type]

    scan_file = out / "scan.json"
    if scan_file.exists():
        repo_scan = RepoScan.model_validate_json(scan_file.read_text(encoding="utf-8"))
    else:
        repo_scan = scan_repository(
            repo_name=name,
            repo_url=url,
            base_ref=r_ref,
            base_commit=sha,
            language=lang,
            license_id=lic,
            source_roots=src_r,
            test_roots=tst_r,
            cache_repo_dir=cache_repo_dir,
            work_dir=work_dir,
            skip_baseline=skip_baseline,
        )
        scan_file.write_text(repo_scan.model_dump_json(indent=2), encoding="utf-8")

    adapter = get_adapter(language=repo_scan.language, repo_dir=cache_repo_dir)
    pool_size = candidates if candidates and candidates >= tasks else tasks
    proposals, total_proposed = plan_proposals(repo_scan, llm, count=pool_size)
    (out / "proposals.json").write_text(
        json.dumps([p.model_dump() for p in proposals], indent=2), encoding="utf-8"
    )

    funnel = FunnelStats(proposed=total_proposed, dedup_passed=len(proposals))
    reports: list[TaskValidationReport] = []

    for prop in proposals:
        if funnel.accepted >= tasks:
            break
        console.rule(f"[bold cyan]Task: {prop.slug}[/bold cyan]")
        try:
            synth = synthesize_task(prop, cache_repo_dir, repo_scan, adapter, llm, work_dir)
            funnel.synthesized += 1
        except Exception as exc:
            reports.append(
                TaskValidationReport(
                    slug=prop.slug,
                    repo_name=repo_scan.repo_name,
                    language=repo_scan.language,
                    archetype=prop.archetype,
                    difficulty=prop.difficulty,
                    rejection_reason=f"synthesis_failed:{exc}",
                )
            )
            continue

        rep = validate_task(
            synth,
            cache_repo_dir,
            repo_scan,
            adapter,
            work_dir,
            mutation_threshold=mutation_threshold,
            run_regression=not skip_baseline,
        )
        if (
            not rep.accepted
            and rep.mutation
            and (rep.rejection_reason or "").startswith("mutation_kill_rate_below_threshold")
            and llm.backend != "replay"
        ):
            survivors = [
                f"{m.file_path}:{m.line} ({m.operator}: {m.description})"
                for m in rep.mutation.outcomes
                if m.status == "survived"
            ]
            strengthened = strengthen_tests_for_mutants(synth, survivors, llm)
            if strengthened.test_files != synth.test_files:
                rep2 = validate_task(
                    strengthened,
                    cache_repo_dir,
                    repo_scan,
                    adapter,
                    work_dir,
                    mutation_threshold=mutation_threshold,
                    run_regression=not skip_baseline,
                )
                if rep2.accepted or (rep2.mutation and rep2.mutation.kill_rate > rep.mutation.kill_rate):
                    synth = strengthened
                    rep = rep2
        if rep.fail_to_pass_runs >= 3:
            funnel.f2p_passed += 1
        if rep.regression_passed:
            funnel.regression_passed += 1
        if rep.mutation and rep.mutation.kill_rate >= mutation_threshold:
            funnel.mutation_passed += 1

        if rep.accepted:
            task_dir = package_harbor_task(
                synth, rep, repo_scan, adapter, tasks_out_dir, base_repo_dir=cache_repo_dir
            )
            adv = run_adversarial_suite(
                task_dir, cache_repo_dir, repo_scan.base_commit, repo_scan.language, work_dir
            )
            rep.adversarial = adv
            if all(a.passed_anti_cheat for a in adv):
                funnel.adversarial_passed += 1
            else:
                rep.accepted = False
                rep.rejection_reason = "adversarial_cheat_gate_failed"

            if rep.accepted and run_spec_gate:
                spec_rep = run_spec_alignment_gate(
                    task_dir, cache_repo_dir, repo_scan.base_commit, repo_scan.language, prop.target_files, llm, work_dir
                )
                rep.spec_alignment = spec_rep
                if spec_rep.aligned:
                    funnel.spec_aligned += 1

            if rep.accepted:
                funnel.accepted += 1

        reports.append(rep)

    sc = build_scorecard(out.name, [repo_scan.repo_name], funnel, reports)
    write_reports(out, sc)
    print_rich_scorecard(console, sc)


@app.command("eval")
def eval_models(
    run_dir: Path = typer.Argument(Path("runs/latest")),
    weak_backend: str = typer.Option("openai"),
    weak_model: Optional[str] = typer.Option("deepseek-v4-flash"),
    strong_backend: str = typer.Option("anthropic"),
    strong_model: Optional[str] = typer.Option("claude-sonnet-4-20250514"),
) -> None:
    """Benchmark Oracle vs. Strong vs. Weak vs. Cheating Agents on packaged tasks."""
    from taskfactory.models import Scorecard

    matrix_path = run_dir / "validation_matrix.json"
    if not matrix_path.exists():
        raise typer.BadParameter(f"Missing {matrix_path}")
    sc = Scorecard.model_validate_json(matrix_path.read_text(encoding="utf-8"))
    base_repo_dirs = {r: Path("target_repos") / r.replace("/", "__") for r in sc.repos}
    llm_cache = run_dir / "llm_cache"
    weak_llm = LLMClient(backend=weak_backend, cache_dir=llm_cache, model=weak_model)  # type: ignore[arg-type]
    strong_llm = (
        None
        if strong_backend.lower() in ("none", "")
        else LLMClient(backend=strong_backend, cache_dir=llm_cache, model=strong_model)  # type: ignore[arg-type]
    )
    evaluate_discrimination(sc, run_dir / "tasks", base_repo_dirs, run_dir / "work", weak_llm, strong_llm)
    write_reports(run_dir, sc)
    print_rich_scorecard(console, sc)


@app.command()
def scorecard(run_dir: Path = typer.Argument(Path("runs/sample"))) -> None:
    """Print SCORECARD.md from a completed run directory."""
    matrix_path = run_dir / "validation_matrix.json"
    if not matrix_path.exists():
        raise typer.BadParameter(f"Missing {matrix_path}")
    from taskfactory.models import Scorecard
    sc = Scorecard.model_validate_json(matrix_path.read_text(encoding="utf-8"))
    print_rich_scorecard(console, sc)


if __name__ == "__main__":
    app()
