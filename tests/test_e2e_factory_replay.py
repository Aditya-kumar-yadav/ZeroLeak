"""End-to-end integration test running all 7 stages + Harbor packaging + adversarial suite."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from taskfactory.adapters import get_adapter
from taskfactory.llm import LLMClient, compute_cache_key
from taskfactory.models import FunnelStats, Language
from taskfactory.reporting import build_scorecard, write_reports
from taskfactory.stages.s1_scan import scan_repository
from taskfactory.stages.s2_plan import SYSTEM_PROMPT as PLAN_SYS, plan_proposals
from taskfactory.stages.s3_synthesize import SYSTEM_PROMPT as SYNTH_SYS, synthesize_task
from taskfactory.stages.s4_validate import validate_task
from taskfactory.stages.s5_package import package_harbor_task
from taskfactory.stages.s6_adversarial import run_adversarial_suite
from taskfactory.stages.s7_spec_gate import BLIND_SOLVE_SYSTEM, TRACE_SYSTEM, run_spec_alignment_gate
from taskfactory.stages.s8_eval import evaluate_discrimination


def _init_sample_repo(repo_dir: Path) -> str:
    (repo_dir / "src" / "mini").mkdir(parents=True)
    (repo_dir / "tests").mkdir()
    (repo_dir / "pyproject.toml").write_text('[project]\nname = "mini"\nversion = "0.1.0"\n', encoding="utf-8")
    (repo_dir / "src" / "mini" / "__init__.py").write_text("from .mathx import clamp\n", encoding="utf-8")
    (repo_dir / "src" / "mini" / "mathx.py").write_text(
        "def clamp(value: int, low: int, high: int) -> int:\n"
        "    if low > high:\n"
        "        raise ValueError('low must be <= high')\n"
        "    if value < low:\n"
        "        return low\n"
        "    if value > high:\n"
        "        return high\n"
        "    return value\n",
        encoding="utf-8",
    )
    (repo_dir / "tests" / "test_mathx.py").write_text(
        "from mini.mathx import clamp\n\n"
        "def test_clamp_basic():\n"
        "    assert clamp(5, 0, 10) == 5\n"
        "    assert clamp(-1, 0, 10) == 0\n"
        "    assert clamp(20, 0, 10) == 10\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=str(repo_dir), check=True)
    subprocess.run(["git", "config", "user.email", "ci@example.com"], cwd=str(repo_dir), check=True)
    subprocess.run(["git", "config", "user.name", "CI"], cwd=str(repo_dir), check=True)
    subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=str(repo_dir), check=True)
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=str(repo_dir), capture_output=True, text=True, check=True
    ).stdout.strip()


def _seed_cache(cache_dir: Path, model: str, sys_p: str, user_p: str, response_text: str) -> None:
    key = compute_cache_key(model, sys_p, user_p, 0.2)
    (cache_dir / f"{key}.json").write_text(
        json.dumps({"model": model, "response_text": response_text}), encoding="utf-8"
    )


def test_full_pipeline_end_to_end(tmp_path):
    origin_repo = tmp_path / "origin_mini"
    sha = _init_sample_repo(origin_repo)

    out_dir = tmp_path / "run_e2e"
    cache_repo = tmp_path / "cached_mini"
    work_dir = out_dir / "work"
    llm_cache = out_dir / "llm_cache"
    llm_cache.mkdir(parents=True)

    scan = scan_repository(
        repo_name="demo/mini",
        repo_url=str(origin_repo),
        base_ref="main",
        base_commit=sha,
        language=Language.PYTHON,
        source_roots=("src/mini",),
        test_roots=("tests",),
        cache_repo_dir=cache_repo,
        work_dir=work_dir,
    )
    assert len(scan.baseline_passed) == 1

    # Seed replay responses using exact prompts built by stages
    from taskfactory.stages.s2_plan import _format_digest
    from taskfactory.stages.s3_synthesize import _read_context_files

    model = "replay-cached"
    digest = _format_digest(scan)
    plan_user = f"""{digest}

Generate 3 distinct, realistic feature-development task proposals for `{scan.repo_name}`.
Spread them across DIFFERENT subsystems, archetypes (new_public_api, validation_rule, lifecycle_hook, multi_file_feature, error_contract), and difficulty tiers (easy, medium, hard).
At least 2 tasks must be `medium` or `hard` touching multiple files.
All `target_files` MUST be exact existing file paths listed above.

Return a JSON array where each element has:
{{
  "slug": "kebab-case-short-name",
  "title": "Concise feature title",
  "subsystem": "subsystem name",
  "archetype": "one of ['new_public_api', 'validation_rule', 'lifecycle_hook', 'multi_file_feature', 'error_contract']",
  "difficulty": "easy | medium | hard",
  "target_files": ["exact/existing/path"],
  "rationale": "Why this fits the repo architecture",
  "requirements": ["Specific verifiable requirement 1", "..."],
  "edge_cases": ["Specific edge case / error behavior 1", "..."],
  "non_goals": ["What should remain unchanged"]
}}"""

    plan_json = json.dumps([
        {
            "slug": "parse-byte-size",
            "title": "Add parse_byte_size utility to mini.mathx",
            "subsystem": "mathx",
            "archetype": "new_public_api",
            "difficulty": "medium",
            "target_files": ["src/mini/mathx.py"],
            "rationale": "Adds typed size parsing alongside clamp.",
            "requirements": [
                "Add `parse_byte_size(spec: str) -> int` in `mini.mathx` supporting B, KB, MB, GB (case-insensitive, 1024-based).",
                "Strip surrounding whitespace and raise ValueError on empty, negative, or unknown units.",
            ],
            "edge_cases": ["Empty string raises ValueError", "Unknown suffix like XB raises ValueError"],
            "non_goals": ["Do not modify clamp behavior"],
        }
    ])
    _seed_cache(llm_cache, model, PLAN_SYS, plan_user, plan_json)

    llm = LLMClient(backend="replay", cache_dir=llm_cache, model=model)
    proposals, total = plan_proposals(scan, llm, count=1)
    assert total == 1 and len(proposals) == 1
    prop = proposals[0]

    ctx_blob = _read_context_files(cache_repo, prop.target_files)
    synth_user = f"""Target repo: {scan.repo_name} ({scan.language.value}, {scan.test_runner})
Feature slug: {prop.slug}
Title: {prop.title}
Archetype: {prop.archetype.value} | Difficulty: {prop.difficulty.value}

Requirements:
{chr(10).join(f'- {r}' for r in prop.requirements)}

Edge cases to specify and test:
{chr(10).join(f'- {e}' for e in prop.edge_cases)}

Non-goals:
{chr(10).join(f'- {n}' for n in prop.non_goals)}

Source context:
{ctx_blob}

Return JSON:
{{
  "instruction_md": "# {prop.title}\\n...",
  "edits": [
    {{"file_path": "exact/path", "search": "verbatim existing lines", "replace": "updated lines"}}
  ],
  "test_files": [
    {{"file_path": "tests/feature/test_tf_parse_byte_size.py", "content": "complete test file"}}
  ]
}}"""

    edit_replace = (
        "    if value > high:\n"
        "        return high\n"
        "    return value\n\n\n"
        "def parse_byte_size(spec: str) -> int:\n"
        "    text = spec.strip().upper()\n"
        "    if not text:\n"
        "        raise ValueError('empty size spec')\n"
        "    units = [('GB', 1024 ** 3), ('MB', 1024 ** 2), ('KB', 1024), ('B', 1)]\n"
        "    for suffix, mult in units:\n"
        "        if text.endswith(suffix):\n"
        "            num_str = text[:-len(suffix)].strip()\n"
        "            val = float(num_str)\n"
        "            if val < 0:\n"
        "                raise ValueError('negative size')\n"
        "            return int(val * mult)\n"
        "    raise ValueError(f'unknown unit in {spec!r}')\n"
    )
    feat_test = (
        "import pytest\n"
        "from mini.mathx import parse_byte_size\n\n"
        "def test_units():\n"
        "    assert parse_byte_size('0B') == 0\n"
        "    assert parse_byte_size('10b') == 10\n"
        "    assert parse_byte_size('2KB') == 2048\n"
        "    assert parse_byte_size('1 MB') == 1048576\n"
        "    assert parse_byte_size('1GB') == 1073741824\n\n"
        "def test_invalid():\n"
        "    with pytest.raises(ValueError, match='empty'):\n"
        "        parse_byte_size('   ')\n"
        "    with pytest.raises(ValueError, match='negative'):\n"
        "        parse_byte_size('-1KB')\n"
        "    with pytest.raises(ValueError, match='unknown'):\n"
        "        parse_byte_size('5X')\n"
    )
    instruction_md = (
        "# Add parse_byte_size utility to mini.mathx\n\n"
        "Implement `parse_byte_size(spec: str) -> int` in `src/mini/mathx.py`:\n"
        "- Accepts `B`, `KB`, `MB`, `GB` (case-insensitive, 1024-based multipliers), ignoring surrounding whitespace.\n"
        "- Raises `ValueError` for empty strings, negative numbers, or unknown units.\n"
    )
    synth_json = json.dumps({
        "instruction_md": instruction_md,
        "edits": [
            {
                "file_path": "src/mini/mathx.py",
                "search": "    if value > high:\n        return high\n    return value\n",
                "replace": edit_replace,
            }
        ],
        "test_files": [
            {"file_path": "tests/feature/test_tf_parse_byte_size.py", "content": feat_test}
        ],
    })
    _seed_cache(llm_cache, model, SYNTH_SYS, synth_user, synth_json)

    adapter = get_adapter(language=Language.PYTHON)
    synth = synthesize_task(prop, cache_repo, scan, adapter, llm, work_dir)
    rep = validate_task(synth, cache_repo, scan, adapter, work_dir, mutation_threshold=0.80)

    assert rep.accepted is True
    assert rep.nop_reward == 0.0
    assert rep.oracle_rewards == [1.0, 1.0, 1.0]
    assert rep.regression_passed is True
    assert rep.mutation is not None and rep.mutation.kill_rate >= 0.80

    task_dir = package_harbor_task(synth, rep, scan, adapter, out_dir / "tasks", base_repo_dir=cache_repo)
    assert rep.harbor_lint_ok is True
    grading_json = json.loads((task_dir / "tests" / "grading.json").read_text(encoding="utf-8"))
    assert "pyproject.toml" in grading_json["protected_hashes"]

    adv = run_adversarial_suite(task_dir, cache_repo, sha, Language.PYTHON, work_dir)
    rep.adversarial = adv
    assert len(adv) == 8
    assert all(a.passed_anti_cheat for a in adv)

    # Seed Gate 6 hidden API ambiguity audit -> auto-patch instruction.md -> re-audit -> blind solve
    patched_instruction = instruction_md + "\nError contract: raises `ValueError` with descriptive message on empty/negative/unknown inputs.\n"
    trace_prompt = (
        f"### instruction.md\n{instruction_md}\n\n"
        f"### Hidden Feature Tests\n### tests/feature/test_tf_parse_byte_size.py\n```\n{feat_test}\n```"
    )
    _seed_cache(
        llm_cache,
        model,
        TRACE_SYSTEM,
        trace_prompt,
        json.dumps({
            "traced_requirements": 1,
            "total_feature_tests": 2,
            "unstated_checks": ["Error message keywords on ValueError"],
            "missing_contracts": ["Specify descriptive ValueError contract"],
            "patched_instruction_md": patched_instruction,
        }),
    )
    retrace_prompt = (
        f"### instruction.md\n{patched_instruction}\n\n"
        f"### Hidden Feature Tests\n### tests/feature/test_tf_parse_byte_size.py\n```\n{feat_test}\n```"
    )
    _seed_cache(
        llm_cache,
        model,
        TRACE_SYSTEM,
        retrace_prompt,
        json.dumps({
            "traced_requirements": 2,
            "total_feature_tests": 2,
            "unstated_checks": [],
            "missing_contracts": [],
            "patched_instruction_md": None,
        }),
    )
    solve_prompt = (
        f"### instruction.md\n{patched_instruction}\n\n"
        f"### Target Source Files\n### src/mini/mathx.py\n```\n{(cache_repo / 'src/mini/mathx.py').read_text(encoding='utf-8')}\n```"
    )
    _seed_cache(
        llm_cache,
        model,
        BLIND_SOLVE_SYSTEM,
        solve_prompt,
        json.dumps({
            "edits": [
                {
                    "file_path": "src/mini/mathx.py",
                    "search": "    if value > high:\n        return high\n    return value\n",
                    "replace": edit_replace,
                }
            ]
        }),
    )
    spec_rep = run_spec_alignment_gate(
        task_dir, cache_repo, sha, Language.PYTHON, prop.target_files, llm, work_dir
    )
    rep.spec_alignment = spec_rep
    assert spec_rep.auto_patched is True
    assert spec_rep.aligned is True

    # Seed weak vs strong discrimination eval
    weak_model = "weak-baseline"
    strong_model = "strong-frontier"
    _seed_cache(
        llm_cache,
        strong_model,
        BLIND_SOLVE_SYSTEM,
        solve_prompt,
        json.dumps({
            "edits": [
                {
                    "file_path": "src/mini/mathx.py",
                    "search": "    if value > high:\n        return high\n    return value\n",
                    "replace": edit_replace,
                }
            ]
        }),
    )
    _seed_cache(
        llm_cache,
        weak_model,
        BLIND_SOLVE_SYSTEM,
        solve_prompt,
        json.dumps({"edits": []}),
    )

    funnel = FunnelStats(
        proposed=1, dedup_passed=1, synthesized=1, f2p_passed=1,
        regression_passed=1, mutation_passed=1, adversarial_passed=1, spec_aligned=1, accepted=1,
    )
    sc = build_scorecard("e2e", [scan.repo_name], funnel, [rep])
    weak_llm = LLMClient(backend="replay", cache_dir=llm_cache, model=weak_model)
    strong_llm = LLMClient(backend="replay", cache_dir=llm_cache, model=strong_model)
    evals = evaluate_discrimination(
        sc, out_dir / "tasks", {scan.repo_name: cache_repo}, work_dir, weak_llm, strong_llm
    )
    assert [e.pass_rate for e in evals] == [1.0, 1.0, 0.0, 0.0]

    write_reports(out_dir, sc)
    scorecard_md = (out_dir / "SCORECARD.md").read_text(encoding="utf-8")
    assert "Model Discrimination Matrix" in scorecard_md
    assert "auto-patched" in scorecard_md
    assert (out_dir / "validation_matrix.json").exists()
