"""Seed runs/demo Python + TypeScript fixtures and SHA-256 replay cache."""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if _SRC.exists() and str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from taskfactory.llm import compute_cache_key
from taskfactory.models import Language
from taskfactory.stages.s1_scan import scan_repository
from taskfactory.stages.s2_plan import SYSTEM_PROMPT as PLAN_SYS, _format_digest
from taskfactory.stages.s3_synthesize import SYSTEM_PROMPT as SYNTH_SYS, _read_context_files
from taskfactory.stages.s7_spec_gate import BLIND_SOLVE_SYSTEM, TRACE_SYSTEM


def _force_rmtree(path: Path) -> None:
    if not path.exists():
        return
    def _on_err(func, p, _exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError:
            pass
    shutil.rmtree(path, onerror=_on_err)


def _seed(cache_dir: Path, model: str, sys_p: str, user_p: str, response: str) -> None:
    key = compute_cache_key(model, sys_p, user_p, 0.2, 42, "1.4")
    (cache_dir / f"{key}.json").write_text(
        json.dumps({"model": model, "response_text": response}, indent=2), encoding="utf-8"
    )


def _init_git(repo: Path, msg: str) -> str:
    subprocess.run(["git", "init", "-q"], cwd=str(repo), check=True)
    subprocess.run(["git", "config", "user.email", "demo@taskfactory.dev"], cwd=str(repo), check=True)
    subprocess.run(["git", "config", "user.name", "Demo"], cwd=str(repo), check=True)
    subprocess.run(["git", "add", "."], cwd=str(repo), check=True)
    subprocess.run(["git", "commit", "-q", "-m", msg], cwd=str(repo), check=True)
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=str(repo), capture_output=True, text=True, check=True
    ).stdout.strip()


def _link_nm(src_repo: Path, dst_repo: Path) -> None:
    src_nm = src_repo / "node_modules"
    dst_nm = dst_repo / "node_modules"
    if src_nm.exists() and not dst_nm.exists():
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(dst_nm), str(src_nm)], capture_output=True, check=False)
        else:
            os.symlink(src_nm, dst_nm, target_is_directory=True)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    demo = root / "runs" / "demo"
    if demo.exists():
        _force_rmtree(demo)

    # 1. Python fixture repo (demo/toolkit)
    py_fixture = demo / "fixture_repo"
    (py_fixture / "src" / "toolkit").mkdir(parents=True)
    (py_fixture / "tests").mkdir()
    (py_fixture / "pyproject.toml").write_text('[project]\nname = "toolkit"\nversion = "0.1.0"\n', encoding="utf-8")
    (py_fixture / "src" / "toolkit" / "__init__.py").write_text(
        "from .sizes import clamp\nfrom .slugs import normalize_slug\nfrom .retry import compute_backoff\n",
        encoding="utf-8",
    )
    (py_fixture / "src" / "toolkit" / "sizes.py").write_text(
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
    (py_fixture / "src" / "toolkit" / "slugs.py").write_text(
        "import re\n\n\n"
        "def normalize_slug(text: str) -> str:\n"
        "    cleaned = re.sub(r'[^a-z0-9]+', '-', text.strip().lower()).strip('-')\n"
        "    if not cleaned:\n"
        "        raise ValueError('empty slug')\n"
        "    return cleaned\n",
        encoding="utf-8",
    )
    (py_fixture / "src" / "toolkit" / "retry.py").write_text(
        "def compute_backoff(attempt: int, base: float = 1.0) -> float:\n"
        "    if attempt < 0:\n"
        "        raise ValueError('attempt must be non-negative')\n"
        "    return base * (2 ** attempt)\n",
        encoding="utf-8",
    )
    (py_fixture / "tests" / "test_toolkit.py").write_text(
        "from toolkit import clamp, normalize_slug, compute_backoff\n\n"
        "def test_baseline():\n"
        "    assert clamp(5, 0, 10) == 5\n"
        "    assert normalize_slug('Hello World!') == 'hello-world'\n"
        "    assert compute_backoff(2, 0.5) == 2.0\n",
        encoding="utf-8",
    )
    py_sha = _init_git(py_fixture, "initial python toolkit")

    # 2. TypeScript fixture repo (demo/ts-validator) with local vitest
    ts_fixture = demo / "ts_fixture_repo"
    (ts_fixture / "src" / "__tests__").mkdir(parents=True)
    (ts_fixture / ".gitignore").write_text("node_modules/\n", encoding="utf-8")
    (ts_fixture / "package.json").write_text(
        json.dumps({
            "name": "ts-validator",
            "version": "0.1.0",
            "private": True,
            "type": "module",
            "scripts": {"test": "vitest run"},
            "devDependencies": {"typescript": "^5.7.0", "vitest": "^2.1.0"},
        }, indent=2),
        encoding="utf-8",
    )
    (ts_fixture / "tsconfig.json").write_text(
        json.dumps({"compilerOptions": {"target": "ES2022", "module": "ESNext", "moduleResolution": "bundler", "strict": True}}, indent=2),
        encoding="utf-8",
    )
    (ts_fixture / "src" / "validator.ts").write_text(
        "export function inRange(value: number, min: number, max: number): boolean {\n"
        "  if (min > max) {\n"
        "    throw new Error('min must be <= max');\n"
        "  }\n"
        "  return value >= min && value <= max;\n"
        "}\n",
        encoding="utf-8",
    )
    (ts_fixture / "src" / "__tests__" / "validator.test.ts").write_text(
        "import { describe, it, expect } from 'vitest';\n"
        "import { inRange } from '../validator.js';\n\n"
        "describe('inRange', () => {\n"
        "  it('checks bounds', () => {\n"
        "    expect(inRange(5, 1, 10)).toBe(true);\n"
        "    expect(inRange(0, 1, 10)).toBe(false);\n"
        "  });\n"
        "});\n",
        encoding="utf-8",
    )
    subprocess.run(
        ["npm", "install", "--silent", "--no-audit", "--no-fund"],
        cwd=str(ts_fixture),
        shell=(os.name == "nt"),
        check=True,
    )
    ts_sha = _init_git(ts_fixture, "initial ts validator")

    tmp_scan = demo / "_tmp_scan"
    py_scan = scan_repository(
        repo_name="demo/toolkit",
        repo_url=str(py_fixture),
        base_ref="main",
        base_commit=py_sha,
        language=Language.PYTHON,
        source_roots=("src/toolkit",),
        test_roots=("tests",),
        cache_repo_dir=tmp_scan / "py_repo",
        work_dir=tmp_scan / "py_work",
    )

    # Pre-link node_modules into ts cache clone so scan runs offline in <2s
    ts_cache_tmp = tmp_scan / "ts_repo"
    subprocess.run(["git", "clone", "--quiet", str(ts_fixture), str(ts_cache_tmp)], check=True)
    _link_nm(ts_fixture, ts_cache_tmp)
    ts_scan = scan_repository(
        repo_name="demo/ts-validator",
        repo_url=str(ts_fixture),
        base_ref="main",
        base_commit=ts_sha,
        language=Language.TYPESCRIPT,
        source_roots=("src",),
        test_roots=("src/__tests__",),
        cache_repo_dir=ts_cache_tmp,
        work_dir=tmp_scan / "ts_work",
    )

    llm_cache = demo / "llm_cache"
    llm_cache.mkdir(parents=True)
    model = "replay-cached"

    def _plan_prompt(scan, count: int) -> str:
        digest = _format_digest(scan)
        return f"""{digest}

Generate {count + 2} distinct, realistic feature-development task proposals for `{scan.repo_name}`.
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

    py_proposals = [
        {
            "slug": "parse-byte-size",
            "title": "Add parse_byte_size utility to toolkit.sizes",
            "subsystem": "sizes",
            "archetype": "new_public_api",
            "difficulty": "easy",
            "target_files": ["src/toolkit/sizes.py"],
            "rationale": "Extends sizes module with human-readable byte parsing.",
            "requirements": [
                "Add `parse_byte_size(spec: str) -> int` supporting B, KB, MB, GB (case-insensitive, 1024-based).",
                "Raise ValueError on empty, negative, or unknown units.",
            ],
            "edge_cases": ["'0B' returns 0", "Whitespace-only raises ValueError"],
            "non_goals": ["Do not modify clamp"],
        },
        {
            "slug": "slug-max-length",
            "title": "Add max_length truncation to normalize_slug",
            "subsystem": "slugs",
            "archetype": "validation_rule",
            "difficulty": "medium",
            "target_files": ["src/toolkit/slugs.py"],
            "rationale": "Prevents oversized slugs while enforcing positive length validation.",
            "requirements": [
                "Add optional `max_length: int | None = None` to `normalize_slug(text, max_length=None)`.",
                "Raise ValueError when `max_length <= 0`.",
            ],
            "edge_cases": ["max_length=0 raises ValueError", "Trailing hyphen after cut is stripped"],
            "non_goals": ["Do not change default normalize_slug(text) behavior"],
        },
        {
            "slug": "retry-budget-cap",
            "title": "Add max_delay cap to compute_backoff",
            "subsystem": "retry",
            "archetype": "error_contract",
            "difficulty": "hard",
            "target_files": ["src/toolkit/retry.py"],
            "rationale": "Adds bounded backoff capping and deterministic validation.",
            "requirements": [
                "Extend `compute_backoff(attempt: int, base: float = 1.0, max_delay: float | None = None) -> float`.",
                "Validate `base > 0` and `max_delay > 0` when provided.",
                "Cap computed delay at `max_delay`.",
            ],
            "edge_cases": ["attempt=0 returns min(base, max_delay)", "max_delay=0 raises ValueError"],
            "non_goals": ["Keep existing 2-arg call compatible"],
        },
    ]
    ts_proposals = [
        {
            "slug": "clamp-range-ts",
            "title": "Add clampNumber helper to src/validator.ts",
            "subsystem": "validator",
            "archetype": "new_public_api",
            "difficulty": "medium",
            "target_files": ["src/validator.ts"],
            "rationale": "Adds companion clamping helper alongside inRange.",
            "requirements": [
                "Export `clampNumber(value: number, min: number, max: number): number` in `src/validator.ts`.",
                "Throw Error('min must be <= max') when `min > max`, otherwise clamp value into `[min, max]`.",
            ],
            "edge_cases": ["min === max returns min", "value below min returns min"],
            "non_goals": ["Do not modify inRange"],
        }
    ]
    _seed(llm_cache, model, PLAN_SYS, _plan_prompt(py_scan, 3), json.dumps(py_proposals))
    _seed(llm_cache, model, PLAN_SYS, _plan_prompt(ts_scan, 1), json.dumps(ts_proposals))

    # Build synthesis + spec-gate + eval cache for all 4 tasks
    specs = [
        (
            py_scan,
            tmp_scan / "py_repo",
            py_proposals[0],
            "    if value > high:\n        return high\n    return value\n",
            (
                "    if value > high:\n        return high\n    return value\n\n\n"
                "def parse_byte_size(spec: str) -> int:\n"
                "    text = spec.strip().upper()\n"
                "    if not text:\n"
                "        raise ValueError('empty size spec')\n"
                "    units = [('GB', 1024 ** 3), ('MB', 1024 ** 2), ('KB', 1024), ('B', 1)]\n"
                "    for suffix, mult in units:\n"
                "        if text.endswith(suffix):\n"
                "            val = float(text[:-len(suffix)].strip())\n"
                "            if val < 0:\n"
                "                raise ValueError('negative size')\n"
                "            return int(val * mult)\n"
                "    raise ValueError(f'unknown unit in {spec!r}')\n"
            ),
            "tests/feature/test_tf_parse_byte_size.py",
            (
                "import pytest\nfrom toolkit.sizes import parse_byte_size\n\n"
                "def test_units():\n"
                "    assert parse_byte_size('0B') == 0\n"
                "    assert parse_byte_size('2kb') == 2048\n"
                "    assert parse_byte_size('1 MB') == 1048576\n"
                "    assert parse_byte_size('1GB') == 1073741824\n\n"
                "def test_errors():\n"
                "    with pytest.raises(ValueError, match='empty'):\n        parse_byte_size('  ')\n"
                "    with pytest.raises(ValueError, match='negative'):\n        parse_byte_size('-1KB')\n"
                "    with pytest.raises(ValueError, match='unknown'):\n        parse_byte_size('5X')\n"
            ),
            "# Add parse_byte_size\n\nImplement `parse_byte_size(spec: str) -> int` in `src/toolkit/sizes.py` supporting `B`, `KB`, `MB`, `GB` (1024-based, case-insensitive). Raise `ValueError` on empty, negative, or unknown units.\n",
            None,   # no auto-patch needed
            True,   # strong passes
            True,   # weak passes (1/4)
        ),
        (
            py_scan,
            tmp_scan / "py_repo",
            py_proposals[1],
            "def normalize_slug(text: str) -> str:\n    cleaned = re.sub(r'[^a-z0-9]+', '-', text.strip().lower()).strip('-')\n    if not cleaned:\n        raise ValueError('empty slug')\n    return cleaned\n",
            (
                "def normalize_slug(text: str, max_length: int | None = None) -> str:\n"
                "    if max_length is not None and max_length <= 0:\n"
                "        raise ValueError('max_length must be positive')\n"
                "    cleaned = re.sub(r'[^a-z0-9]+', '-', text.strip().lower()).strip('-')\n"
                "    if max_length is not None:\n"
                "        cleaned = cleaned[:max_length].rstrip('-')\n"
                "    if not cleaned:\n"
                "        raise ValueError('empty slug')\n"
                "    return cleaned\n"
            ),
            "tests/feature/test_tf_slug_max_length.py",
            (
                "import pytest\nfrom toolkit.slugs import normalize_slug\n\n"
                "def test_truncate():\n"
                "    assert normalize_slug('Hello World Test', max_length=6) == 'hello'\n"
                "    assert normalize_slug('Hello World', max_length=1) == 'h'\n\n"
                "def test_invalid():\n"
                "    with pytest.raises(ValueError, match='positive'):\n        normalize_slug('abc', max_length=0)\n"
                "    with pytest.raises(ValueError, match='empty'):\n        normalize_slug('---', max_length=5)\n"
            ),
            # Intentionally omits ValueError contract on first pass -> triggers s7_spec_gate 1-shot auto-patch!
            "# Add max_length to normalize_slug\n\nUpdate `normalize_slug(text: str, max_length: int | None = None) -> str` in `src/toolkit/slugs.py` to truncate slugs and strip trailing `-`.\n",
            "# Add max_length to normalize_slug\n\nUpdate `normalize_slug(text: str, max_length: int | None = None) -> str` in `src/toolkit/slugs.py`. Raise `ValueError` ('positive' if `max_length <= 0`, 'empty' if empty after slicing) and strip trailing `-`.\n",
            True,   # strong passes (2/4)
            False,  # weak fails
        ),
        (
            py_scan,
            tmp_scan / "py_repo",
            py_proposals[2],
            "def compute_backoff(attempt: int, base: float = 1.0) -> float:\n    if attempt < 0:\n        raise ValueError('attempt must be non-negative')\n    return base * (2 ** attempt)\n",
            (
                "def compute_backoff(attempt: int, base: float = 1.0, max_delay: float | None = None) -> float:\n"
                "    if attempt < 0:\n        raise ValueError('attempt must be non-negative')\n"
                "    if base <= 0:\n        raise ValueError('base must be positive')\n"
                "    if max_delay is not None and max_delay <= 0:\n        raise ValueError('max_delay must be positive')\n"
                "    delay = base * (2 ** attempt)\n"
                "    if max_delay is not None and delay > max_delay:\n        return max_delay\n"
                "    return delay\n"
            ),
            "tests/feature/test_tf_retry_budget_cap.py",
            (
                "import pytest\nfrom toolkit.retry import compute_backoff\n\n"
                "def test_cap():\n"
                "    assert compute_backoff(0, base=2.0, max_delay=5.0) == 2.0\n"
                "    assert compute_backoff(0, base=2.0, max_delay=2.0) == 2.0\n"
                "    assert compute_backoff(1, base=2.0, max_delay=4.0) == 4.0\n"
                "    assert compute_backoff(3, base=1.0, max_delay=5.0) == 5.0\n\n"
                "def test_errors():\n"
                "    with pytest.raises(ValueError, match='base'):\n        compute_backoff(1, base=0.0)\n"
                "    with pytest.raises(ValueError, match='max_delay'):\n        compute_backoff(1, base=1.0, max_delay=0.0)\n"
                "    with pytest.raises(ValueError, match='attempt'):\n        compute_backoff(-1, base=1.0)\n"
            ),
            "# Add max_delay cap to compute_backoff\n\nExtend `compute_backoff(attempt: int, base: float = 1.0, max_delay: float | None = None) -> float` in `src/toolkit/retry.py`. Raise `ValueError` when `attempt < 0`, `base <= 0`, or `max_delay <= 0`, and cap delay at `max_delay`.\n",
            None,
            False,  # strong fails Hard tier (3/4 = 75.0%)
            False,  # weak fails (1/4 = 25.0%)
        ),
        (
            ts_scan,
            ts_cache_tmp,
            ts_proposals[0],
            "  return value >= min && value <= max;\n}\n",
            (
                "  return value >= min && value <= max;\n}\n\n"
                "export function clampNumber(value: number, min: number, max: number): number {\n"
                "  if (min > max) {\n"
                "    throw new Error('min must be <= max');\n"
                "  }\n"
                "  if (value < min) {\n"
                "    return min;\n"
                "  }\n"
                "  if (value > max) {\n"
                "    return max;\n"
                "  }\n"
                "  return value;\n"
                "}\n"
            ),
            "src/__tests__/feature_clamp_range_ts.test.ts",
            (
                "import { describe, it, expect } from 'vitest';\n"
                "import { clampNumber } from '../validator.js';\n\n"
                "describe('clampNumber', () => {\n"
                "  it('clamps below, inside, and above bounds', () => {\n"
                "    expect(clampNumber(-5, 0, 10)).toBe(0);\n"
                "    expect(clampNumber(0, 0, 10)).toBe(0);\n"
                "    expect(clampNumber(5, 0, 10)).toBe(5);\n"
                "    expect(clampNumber(10, 0, 10)).toBe(10);\n"
                "    expect(clampNumber(25, 0, 10)).toBe(10);\n"
                "    expect(clampNumber(3, 3, 3)).toBe(3);\n"
                "  });\n"
                "  it('throws Error when min > max', () => {\n"
                "    expect(() => clampNumber(5, 10, 1)).toThrow(Error);\n"
                "  });\n"
                "});\n"
            ),
            "# Add clampNumber helper\n\nExport `clampNumber(value: number, min: number, max: number): number` in `src/validator.ts`. Throw `Error` if `min > max`, otherwise clamp `value` within `[min, max]`.\n",
            None,
            True,   # strong passes TypeScript task (3/4 = 75.0%)
            False,  # weak fails TypeScript task (1/4 = 25.0%)
        ),
    ]

    for scan_obj, repo_p, prop, search_s, replace_s, tf_path, tf_body, inst_md, patched_md, strong_ok, weak_ok in specs:
        slug = prop["slug"]
        t_files = prop["target_files"]
        ctx = _read_context_files(repo_p, t_files)
        synth_user = f"""Target repo: {scan_obj.repo_name} ({scan_obj.language.value}, {scan_obj.test_runner})
Feature slug: {slug}
Title: {prop['title']}
Archetype: {prop['archetype']} | Difficulty: {prop['difficulty']}

Requirements:
{chr(10).join(f'- {r}' for r in prop['requirements'])}

Edge cases to specify and test:
{chr(10).join(f'- {e}' for e in prop['edge_cases'])}

Non-goals:
{chr(10).join(f'- {n}' for n in prop['non_goals'])}

Source context:
{ctx}

Return JSON:
{{
  "instruction_md": "# {prop['title']}\\n...",
  "edits": [
    {{"file_path": "exact/path", "search": "verbatim existing lines", "replace": "updated lines"}}
  ],
  "test_files": [
    {{"file_path": "{tf_path}", "content": "complete test file"}}
  ]
}}"""
        _seed(
            llm_cache,
            model,
            SYNTH_SYS,
            synth_user,
            json.dumps({
                "instruction_md": inst_md,
                "edits": [{"file_path": t_files[0], "search": search_s, "replace": replace_s}],
                "test_files": [{"file_path": tf_path, "content": tf_body}],
            }),
        )

        trace_p = f"### instruction.md\n{inst_md}\n\n### Hidden Feature Tests\n### {tf_path}\n```\n{tf_body}\n```"
        if patched_md:
            _seed(
                llm_cache,
                model,
                TRACE_SYSTEM,
                trace_p,
                json.dumps({
                    "traced_requirements": 1,
                    "total_feature_tests": 2,
                    "unstated_checks": ["Missing ValueError keyword contract"],
                    "missing_contracts": ["Specify ValueError condition"],
                    "patched_instruction_md": patched_md,
                }),
            )
            retrace_p = f"### instruction.md\n{patched_md}\n\n### Hidden Feature Tests\n### {tf_path}\n```\n{tf_body}\n```"
            _seed(
                llm_cache,
                model,
                TRACE_SYSTEM,
                retrace_p,
                json.dumps({"traced_requirements": 2, "total_feature_tests": 2, "unstated_checks": [], "missing_contracts": [], "patched_instruction_md": None}),
            )
            final_inst = patched_md
        else:
            _seed(
                llm_cache,
                model,
                TRACE_SYSTEM,
                trace_p,
                json.dumps({"traced_requirements": 2, "total_feature_tests": 2, "unstated_checks": [], "missing_contracts": [], "patched_instruction_md": None}),
            )
            final_inst = inst_md

        src_ctx = f"### {t_files[0]}\n```\n{(repo_p / t_files[0]).read_text(encoding='utf-8')[:14000]}\n```"
        solve_p = f"### instruction.md\n{final_inst}\n\n### Target Source Files\n{src_ctx}"
        ok_resp = json.dumps({"edits": [{"file_path": t_files[0], "search": search_s, "replace": replace_s}]})
        fail_resp = json.dumps({"edits": []})

        _seed(llm_cache, model, BLIND_SOLVE_SYSTEM, solve_p, ok_resp)
        _seed(llm_cache, "strong-claude-sonnet", BLIND_SOLVE_SYSTEM, solve_p, ok_resp if strong_ok else fail_resp)
        _seed(llm_cache, "weak-deepseek-flash", BLIND_SOLVE_SYSTEM, solve_p, ok_resp if weak_ok else fail_resp)

    _force_rmtree(tmp_scan)
    print(f"Seeded dual-language Python + TypeScript demo fixtures & replay cache at {demo}")


if __name__ == "__main__":
    main()
