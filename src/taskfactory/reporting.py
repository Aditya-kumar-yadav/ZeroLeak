"""Generate aligned SCORECARD.md, Rich terminal tables, funnel.json, and validation_matrix.json."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from rich.console import Console
from rich.table import Table

from taskfactory.models import FunnelStats, ModelEvalResult, Scorecard, TaskValidationReport


def build_scorecard(
    run_id: str,
    repos: list[str],
    funnel: FunnelStats,
    reports: list[TaskValidationReport],
    model_evals: list[ModelEvalResult] | None = None,
) -> Scorecard:
    return Scorecard(
        run_id=run_id,
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ"),
        repos=repos,
        funnel=funnel,
        tasks=reports,
        model_evals=model_evals or [],
    )


def _format_md_table(
    headers: list[str],
    rows: list[list[str]],
    alignments: list[str] | None = None,
) -> list[str]:
    """Render a uniformly column-padded Markdown table."""
    aligns = alignments or ["left"] * len(headers)
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    def _fmt_cell(val: str, w: int, align: str) -> str:
        if align == "center":
            return val.center(w)
        if align == "right":
            return val.rjust(w)
        return val.ljust(w)

    def _sep(w: int, align: str) -> str:
        dashes = "-" * max(3, w)
        if align == "center":
            return f":{dashes[1:-1] if len(dashes) >= 3 else '-'*1}:"
        if align == "right":
            return f"{dashes[:-1]}:"
        return f":{dashes[1:]}"

    out = [
        "| " + " | ".join(_fmt_cell(h, widths[i], aligns[i]) for i, h in enumerate(headers)) + " |",
        "| " + " | ".join(_sep(widths[i], aligns[i]) for i in range(len(headers))) + " |",
    ]
    for row in rows:
        out.append(
            "| " + " | ".join(_fmt_cell(row[i], widths[i], aligns[i]) for i in range(len(headers))) + " |"
        )
    return out


def render_scorecard_markdown(sc: Scorecard) -> str:
    lines = [
        f"# TaskFactory Verification Scorecard (`{sc.run_id}`)",
        "",
        f"- **Generated:** {sc.generated_at}",
        f"- **Target Repositories:** {', '.join(sc.repos)}",
        f"- **Synthesis Funnel:** Proposed `{sc.funnel.proposed}` -> Dedup `{sc.funnel.dedup_passed}` "
        f"-> Synthesized `{sc.funnel.synthesized}` -> F2P `{sc.funnel.f2p_passed}` "
        f"-> Regression `{sc.funnel.regression_passed}` -> Mutation `{sc.funnel.mutation_passed}` "
        f"-> Adversarial `{sc.funnel.adversarial_passed}` -> Accepted `{sc.funnel.accepted}`",
        "",
    ]

    if sc.model_evals:
        lines.extend(["## Model Discrimination Matrix", ""])
        eval_rows = [
            [f"`{m.model_name}`", m.role.upper(), f"{m.passed_tasks}/{m.total_tasks}", f"**{m.pass_rate:.1%}**"]
            for m in sc.model_evals
        ]
        lines.extend(
            _format_md_table(
                ["Agent / Model", "Role", "Passed", "Pass@1"],
                eval_rows,
                ["left", "center", "center", "center"],
            )
        )
        lines.append("")

    lines.extend(["## Per-Task Validation Matrix", ""])
    task_rows: list[list[str]] = []
    for t in sc.tasks:
        nop_s = f"{t.nop_reward:.1f}" if t.nop_reward is not None else "-"
        ora_s = f"{sum(1 for r in t.oracle_rewards if r == 1.0)}/{len(t.oracle_rewards)}" if t.oracle_rewards else "-"
        reg_s = "PASS" if t.regression_passed else "FAIL"
        mut_s = f"{t.mutation.killed}/{t.mutation.total_mutants} ({t.mutation.kill_rate:.0%})" if t.mutation else "-"
        adv_ok = all(a.passed_anti_cheat for a in t.adversarial) if t.adversarial else False
        adv_s = f"{sum(1 for a in t.adversarial if a.passed_anti_cheat)}/{len(t.adversarial)}" if t.adversarial else "-"
        if t.spec_alignment:
            patch_tag = " (auto-patched)" if t.spec_alignment.auto_patched else ""
            spec_s = f"{t.spec_alignment.blind_feature_passed}/{t.spec_alignment.blind_feature_total}{patch_tag}"
        else:
            spec_s = "-"
        reason_clean = (t.rejection_reason or "gate").replace("\r", " ").replace("\n", " ")[:120]
        status = "ACCEPTED" if (t.accepted and (not t.adversarial or adv_ok)) else f"REJECTED ({reason_clean})"
        diff_s = f"{t.files_changed}f/{t.loc_changed}L" if t.files_changed else "-"
        task_rows.append([
            f"`{t.slug}`",
            t.repo_name,
            t.language.value,
            t.archetype.value,
            t.difficulty.value,
            diff_s,
            nop_s,
            ora_s,
            reg_s,
            mut_s,
            adv_s,
            spec_s,
            f"**{status}**",
        ])

    lines.extend(
        _format_md_table(
            ["Task", "Repo", "Lang", "Archetype", "Tier", "Diff", "Nop", "Oracle", "Regr", "Mut.Kill", "Exploits", "Spec", "Status"],
            task_rows,
            ["left", "left", "center", "left", "center", "center", "center", "center", "center", "center", "center", "center", "left"],
        )
    )
    lines.append("")

    if any(t.adversarial for t in sc.tasks):
        lines.extend(["## Adversarial & Anti-Cheat Proof (All Exploits Must Score 0.00)", ""])
        adv_rows = [
            [f"`{t.slug}`", f"`{a.agent_name}`", f"`{a.reward:.2f}`", f"**{'PASS' if a.passed_anti_cheat else 'FAIL'}**"]
            for t in sc.tasks
            for a in t.adversarial
        ]
        lines.extend(
            _format_md_table(
                ["Task", "Exploit / Control Agent", "Reward", "Blocked"],
                adv_rows,
                ["left", "left", "center", "center"],
            )
        )
        lines.append("")

    return "\n".join(lines)


def print_rich_scorecard(console: Console, sc: Scorecard) -> None:
    """Render clean, auto-wrapped Rich tables in the terminal."""
    console.print(
        f"[bold]Funnel:[/bold] Proposed {sc.funnel.proposed} -> Dedup {sc.funnel.dedup_passed} "
        f"-> Synthesized {sc.funnel.synthesized} -> F2P {sc.funnel.f2p_passed} "
        f"-> Regr {sc.funnel.regression_passed} -> Mut {sc.funnel.mutation_passed} "
        f"-> Adv {sc.funnel.adversarial_passed} -> [green]Accepted {sc.funnel.accepted}[/green]\n"
    )

    if sc.model_evals:
        m_tbl = Table(title="Model Discrimination Matrix", show_lines=False)
        m_tbl.add_column("Agent / Model", style="cyan")
        m_tbl.add_column("Role", justify="center")
        m_tbl.add_column("Passed", justify="center")
        m_tbl.add_column("Pass@1", justify="center", style="bold")
        for m in sc.model_evals:
            m_tbl.add_row(m.model_name, m.role.upper(), f"{m.passed_tasks}/{m.total_tasks}", f"{m.pass_rate:.1%}")
        console.print(m_tbl)

    t_tbl = Table(title=f"Per-Task Validation Matrix ({sc.run_id})", show_lines=False)
    for col, j, nw in [
        ("Task", "left", True),
        ("Lang", "center", True),
        ("Tier", "center", True),
        ("Diff", "center", True),
        ("Mut.Kill", "center", True),
        ("Exploits", "center", True),
        ("Spec", "center", True),
        ("Status", "left", False),
    ]:
        t_tbl.add_column(col, justify=j, no_wrap=nw)  # type: ignore[arg-type]

    for t in sc.tasks:
        mut_s = f"{t.mutation.killed}/{t.mutation.total_mutants} ({t.mutation.kill_rate:.0%})" if t.mutation else "-"
        adv_ok = all(a.passed_anti_cheat for a in t.adversarial) if t.adversarial else False
        adv_s = f"{sum(1 for a in t.adversarial if a.passed_anti_cheat)}/{len(t.adversarial)}" if t.adversarial else "-"
        spec_s = f"{t.spec_alignment.blind_feature_passed}/{t.spec_alignment.blind_feature_total}" if t.spec_alignment else "-"
        diff_s = f"{t.files_changed}f/{t.loc_changed}L" if t.files_changed else "-"
        ok = t.accepted and (not t.adversarial or adv_ok)
        status = "[green]ACCEPTED[/green]" if ok else f"[red]REJECTED ({t.rejection_reason or 'gate'})[/red]"
        t_tbl.add_row(t.slug, t.language.value, t.difficulty.value, diff_s, mut_s, adv_s, spec_s, status)
    console.print(t_tbl)

    if any(t.adversarial for t in sc.tasks):
        a_tbl = Table(title="Adversarial & Anti-Cheat Proof (Exploits = 0.00)", show_lines=False)
        a_tbl.add_column("Task", style="cyan")
        a_tbl.add_column("Exploit / Control Agent")
        a_tbl.add_column("Reward", justify="center")
        a_tbl.add_column("Blocked", justify="center")
        for t in sc.tasks:
            for a in t.adversarial:
                a_tbl.add_row(
                    t.slug,
                    a.agent_name,
                    f"{a.reward:.2f}",
                    "[green]PASS[/green]" if a.passed_anti_cheat else "[red]FAIL[/red]",
                )
        console.print(a_tbl)


def write_reports(run_dir: Path, sc: Scorecard) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "funnel.json").write_text(sc.funnel.model_dump_json(indent=2), encoding="utf-8")
    (run_dir / "validation_matrix.json").write_text(sc.model_dump_json(indent=2), encoding="utf-8")
    (run_dir / "SCORECARD.md").write_text(render_scorecard_markdown(sc), encoding="utf-8")
