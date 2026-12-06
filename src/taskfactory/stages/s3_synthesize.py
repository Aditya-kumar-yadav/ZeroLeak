"""Stage 3: AST-grounded synthesis with exact SEARCH/REPLACE edits and repair loop."""

from __future__ import annotations

import json
import re
from pathlib import Path

from taskfactory.adapters.base import RepoAdapter
from taskfactory.config import DEFAULT_MAX_REPAIR_ATTEMPTS
from taskfactory.git_utils import create_worktree, git_diff, remove_worktree
from taskfactory.llm import LLMClient
from taskfactory.models import (
    NewFileSpec,
    RepoScan,
    SearchReplaceEdit,
    SynthesizedTask,
    TaskProposal,
)

SYSTEM_PROMPT = """You are a senior software engineer creating a high-signal coding evaluation task.
You must produce:
1. `instruction_md`: Clear, unambiguous specification of the new feature, public API signatures, and edge cases.
   NEVER mention test file names, test assertions, or internal implementation hints.
2. `edits`: Exact SEARCH/REPLACE blocks anchored with 3+ lines of verbatim existing code from the provided files.
3. `test_files`: Comprehensive, isolated unit tests covering every requirement AND edge case.

Respond ONLY with valid JSON matching the requested schema."""


def apply_search_replace(repo_dir: Path, edits: list[SearchReplaceEdit]) -> list[str]:
    """Apply exact SEARCH/REPLACE blocks; return list of any mismatch errors."""
    errors: list[str] = []
    for idx, edit in enumerate(edits):
        target = repo_dir / edit.file_path
        if not target.exists():
            errors.append(f"Edit {idx}: file not found: {edit.file_path}")
            continue
        content = target.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        search = edit.search.replace("\r\n", "\n")
        replace = edit.replace.replace("\r\n", "\n")
        occurrences = content.count(search)
        if occurrences == 0:
            errors.append(f"Edit {idx} ({edit.file_path}): SEARCH block not found verbatim.")
            continue
        if occurrences > 1:
            errors.append(f"Edit {idx} ({edit.file_path}): SEARCH block matched {occurrences} times (must be unique).")
            continue
        target.write_text(content.replace(search, replace, 1), encoding="utf-8", newline="\n")
    return errors


def _extract_json_object(raw: str) -> dict:
    cleaned = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    else:
        obj = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if obj:
            cleaned = obj.group(0)
    return json.loads(cleaned)


def _read_context_files(
    repo_dir: Path,
    file_paths: list[str],
    max_chars_per_file: int = 55000,
    query_text: str = "",
) -> str:
    sections: list[str] = []
    keywords = {
        tok
        for tok in re.findall(r"[A-Za-z_][A-Za-z0-9_]{3,}", query_text)
        if tok.lower() not in {"with", "from", "that", "this", "should", "must", "return", "error", "value"}
    }

    for fp in file_paths:
        full = repo_dir / fp
        if not full.exists():
            continue
        raw = full.read_text(encoding="utf-8", errors="replace")
        if len(raw) <= max_chars_per_file or not keywords:
            txt = raw[:max_chars_per_file]
        else:
            # Smart symbol-window slicing for huge files (e.g. zod/src/types.ts ~120KB)
            lines = raw.splitlines()
            keep_ranges: list[tuple[int, int]] = [(0, min(80, len(lines)))]
            for idx, ln in enumerate(lines):
                if any(kw in ln for kw in keywords):
                    keep_ranges.append((max(0, idx - 40), min(len(lines), idx + 120)))
            # Merge overlapping ranges
            merged: list[list[int]] = []
            for s, e in sorted(keep_ranges):
                if not merged or s > merged[-1][1] + 5:
                    merged.append([s, e])
                else:
                    merged[-1][1] = max(merged[-1][1], e)
            chunks = [f"# ... lines {s + 1}-{e} ...\n" + "\n".join(lines[s:e]) for s, e in merged]
            txt = "\n\n".join(chunks)[:max_chars_per_file]
        sections.append(f"### FILE: {fp}\n```\n{txt}\n```")
    return "\n\n".join(sections)


def _default_test_path(scan: RepoScan, slug: str) -> str:
    safe = slug.replace("-", "_")
    if scan.language.value == "python":
        return f"tests/feature/test_tf_{safe}.py"
    return f"src/__tests__/feature_{safe}.test.ts"


def synthesize_task(
    proposal: TaskProposal,
    base_repo_dir: Path,
    scan: RepoScan,
    adapter: RepoAdapter,
    llm: LLMClient,
    work_dir: Path,
    max_repairs: int = DEFAULT_MAX_REPAIR_ATTEMPTS,
) -> SynthesizedTask:
    """Synthesize instruction, reference patch, and feature tests with bounded repair."""
    query_hint = f"{proposal.title} {proposal.rationale} {' '.join(proposal.requirements)}"
    context_blob = _read_context_files(base_repo_dir, proposal.target_files, query_text=query_hint)
    suggested_test_path = _default_test_path(scan, proposal.slug)

    base_prompt = f"""Target repo: {scan.repo_name} ({scan.language.value}, {scan.test_runner})
Feature slug: {proposal.slug}
Title: {proposal.title}
Archetype: {proposal.archetype.value} | Difficulty: {proposal.difficulty.value}

Requirements:
{chr(10).join(f'- {r}' for r in proposal.requirements)}

Edge cases to specify and test:
{chr(10).join(f'- {e}' for e in proposal.edge_cases)}

Non-goals:
{chr(10).join(f'- {n}' for n in proposal.non_goals)}

Source context:
{context_blob}

Return JSON:
{{
  "instruction_md": "# {proposal.title}\\n...",
  "edits": [
    {{"file_path": "exact/path", "search": "verbatim existing lines", "replace": "updated lines"}}
  ],
  "test_files": [
    {{"file_path": "{suggested_test_path}", "content": "complete test file"}}
  ]
}}"""

    repair_feedback = ""
    last_error = ""

    for attempt in range(max_repairs + 1):
        prompt = base_prompt if not repair_feedback else f"{base_prompt}\n\nPREVIOUS ATTEMPT FAILED:\n{repair_feedback}\nFix the JSON edits/tests."
        resp = llm.complete(
            SYSTEM_PROMPT,
            prompt,
            tag=f"synth_{proposal.slug}_try{attempt}",
        )
        payload = _extract_json_object(resp.text)
        instruction_md = payload["instruction_md"].strip() + "\n"
        edits = [SearchReplaceEdit.model_validate(e) for e in payload.get("edits", [])]
        raw_tests = [NewFileSpec.model_validate(t) for t in payload.get("test_files", [])]
        test_files = [
            t for t in raw_tests
            if not t.file_path.endswith("conftest.py") and not t.file_path.startswith("conftest")
        ]
        if not test_files:
            test_files = [NewFileSpec(file_path=suggested_test_path, content=raw_tests[0].content)] if raw_tests else []

        wt = work_dir / f"synth_{proposal.slug}_try{attempt}"
        create_worktree(base_repo_dir, wt, scan.base_commit)
        try:
            adapter.setup_env(wt)
            edit_errors = apply_search_replace(wt, edits)
            if edit_errors:
                last_error = "\n".join(edit_errors)
                repair_feedback = last_error
                continue

            # Compute source-only diff scoped strictly to edited paths (ignores untracked lockfiles/caches)
            solution_patch = git_diff(wt, scan.base_commit, paths=[e.file_path for e in edits])
            if not solution_patch.strip():
                last_error = "Reference edits produced an empty patch."
                repair_feedback = last_error
                continue

            written_tests: list[str] = []
            for tf in test_files:
                dest = wt / tf.file_path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(tf.content.replace("\r\n", "\n"), encoding="utf-8", newline="\n")
                written_tests.append(tf.file_path)

            test_res = adapter.run_tests(wt, test_targets=written_tests, timeout_sec=120)
            if not test_res.passed:
                last_error = f"Feature tests failed (exit={test_res.exit_code}):\n{test_res.output_tail}"
                repair_feedback = last_error
                continue

            return SynthesizedTask(
                proposal=proposal,
                instruction_md=instruction_md,
                edits=edits,
                test_files=test_files,
                feature_test_ids=test_res.passed_ids or written_tests,
                solution_patch=solution_patch,
                repair_attempts=attempt,
            )
        finally:
            remove_worktree(base_repo_dir, wt)

    raise RuntimeError(f"Synthesis failed for {proposal.slug} after {max_repairs + 1} attempts: {last_error}")


def strengthen_tests_for_mutants(
    task: SynthesizedTask,
    surviving_descriptions: list[str],
    llm: LLMClient,
) -> SynthesizedTask:
    """Ask LLM once to add edge-case assertions killing surviving AST mutants without altering solution_patch."""
    test_blobs = "\n\n".join(f"### {tf.file_path}\n```\n{tf.content}\n```" for tf in task.test_files)
    mut_list = "\n".join(f"- {d}" for d in surviving_descriptions[:10])
    prompt = f"""These AST mutants in the reference solution SURVIVED the current feature tests:
{mut_list}

Reference patch:
```diff
{task.solution_patch}
```

Current tests:
{test_blobs}

Return updated `test_files` with stronger assertions covering the missing boundary/error cases (do NOT break existing assertions):
{{"test_files": [{{"file_path": "{task.test_files[0].file_path}", "content": "full updated test file"}}]}}"""
    resp = llm.complete(SYSTEM_PROMPT, prompt, tag=f"mut_strengthen_{task.proposal.slug}")
    payload = _extract_json_object(resp.text)
    raw_tests = [NewFileSpec.model_validate(t) for t in payload.get("test_files", [])]
    filtered = [
        t for t in raw_tests
        if not t.file_path.endswith("conftest.py") and not t.file_path.startswith("conftest")
    ]
    if not filtered:
        return task
    return task.model_copy(update={"test_files": filtered})
