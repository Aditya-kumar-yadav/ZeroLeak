"""Stage 7: Hidden API / naming ambiguity audit with 1-shot instruction.md auto-patch + blind solve."""

from __future__ import annotations

import json
import re
from pathlib import Path

import tree_sitter_python as tspython
import tree_sitter_typescript as tstypescript
from tree_sitter import Language as TSLLanguage, Node, Parser

from taskfactory.adapters import get_adapter
from taskfactory.git_utils import create_worktree, remove_worktree
from taskfactory.llm import LLMClient
from taskfactory.models import Language, SearchReplaceEdit, SpecAlignmentReport
from taskfactory.stages.s3_synthesize import apply_search_replace
from taskfactory.stages.s6_adversarial import _run_grader

TRACE_SYSTEM = """You audit benchmark tasks for Hidden API / Naming Ambiguity.
Extract every public symbol name, type signature, CLI flag, edge-case return value, and error class
asserted in the hidden tests and verify each is explicitly stated in instruction.md.
If anything is missing, return a minimally clarified `patched_instruction_md` (do NOT mention tests).
Respond ONLY with JSON:
{"traced_requirements": int, "total_feature_tests": int, "unstated_checks": [str], "missing_contracts": [str], "patched_instruction_md": str | null}."""

BLIND_SOLVE_SYSTEM = """You are an AI software engineer solving a task from instruction.md alone.
You do NOT have access to hidden tests. Produce exact SEARCH/REPLACE edits.
Respond ONLY with JSON: {"edits": [{"file_path": str, "search": str, "replace": str}]}."""


def extract_test_contract_symbols(feature_root: Path, language: Language) -> list[str]:
    """Deterministically extract imported APIs, exception classes, and CLI flags from hidden tests."""
    symbols: set[str] = set()
    ts_lang = TSLLanguage(tspython.language() if language == Language.PYTHON else tstypescript.language_typescript())
    parser = Parser(ts_lang)

    for test_file in sorted(feature_root.rglob("*")):
        if not test_file.is_file():
            continue
        src = test_file.read_bytes()
        text = src.decode("utf-8", errors="replace")
        tree = parser.parse(src)

        def walk(node: Node) -> None:
            if language == Language.PYTHON and node.type == "import_from_statement":
                mod = node.child_by_field_name("module_name")
                mod_name = src[mod.start_byte : mod.end_byte].decode("utf-8", errors="replace") if mod else ""
                if mod_name and not mod_name.startswith("pytest"):
                    for ch in node.children:
                        if ch.type == "dotted_name" and ch != mod:
                            symbols.add(src[ch.start_byte : ch.end_byte].decode("utf-8", errors="replace"))
                        elif ch.type == "aliased_import":
                            n = ch.child_by_field_name("name")
                            if n:
                                symbols.add(src[n.start_byte : n.end_byte].decode("utf-8", errors="replace"))
            elif language == Language.TYPESCRIPT and node.type == "import_specifier":
                n = node.child_by_field_name("name")
                if n:
                    symbols.add(src[n.start_byte : n.end_byte].decode("utf-8", errors="replace"))
            for ch in node.children:
                walk(ch)

        walk(tree.root_node)

        # Also catch standard raised exception classes & CLI flags (--flag-name)
        for exc in re.findall(r"\b([A-Z][A-Za-z0-9_]*(?:Error|Exception))\b", text):
            symbols.add(exc)
        for flag in re.findall(r"(--[a-z][a-z0-9-]+)", text):
            symbols.add(flag)

    return sorted(symbols)


def _extract_json(raw: str) -> dict:
    cleaned = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    else:
        obj = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if obj:
            cleaned = obj.group(0)
    return json.loads(cleaned)


def run_spec_alignment_gate(
    task_dir: Path,
    base_repo_dir: Path,
    base_commit: str,
    language: Language,
    target_files: list[str],
    spec_llm: LLMClient,
    work_dir: Path,
    *,
    auto_patch: bool = True,
) -> SpecAlignmentReport:
    """Audit hidden API contracts, auto-patch instruction.md once if needed, and run blind solve."""
    inst_path = task_dir / "instruction.md"
    instruction = inst_path.read_text(encoding="utf-8")
    feature_root = task_dir / "tests" / "feature"
    test_blobs = "\n\n".join(
        f"### {p.relative_to(feature_root).as_posix()}\n```\n{p.read_text(encoding='utf-8')}\n```"
        for p in sorted(feature_root.rglob("*"))
        if p.is_file()
    )

    # 1. Deterministic AST contract check + LLM Hidden API Audit + 1-shot auto-patch
    contract_symbols = extract_test_contract_symbols(feature_root, language)
    ast_missing = [s for s in contract_symbols if s not in instruction]

    trace_prompt = f"### instruction.md\n{instruction}\n\n### Hidden Feature Tests\n{test_blobs}"
    trace_resp = spec_llm.complete(TRACE_SYSTEM, trace_prompt, tag=f"spec_trace_{task_dir.name}")
    trace_data = _extract_json(trace_resp.text)
    unstated = list(trace_data.get("unstated_checks", []))
    missing_contracts = sorted(set(list(trace_data.get("missing_contracts", [])) + [f"AST symbol missing from instruction.md: {s}" for s in ast_missing]))
    patched_text = trace_data.get("patched_instruction_md")
    auto_patched = False

    if auto_patch and (unstated or missing_contracts) and isinstance(patched_text, str) and patched_text.strip():
        instruction = patched_text.strip() + "\n"
        inst_path.write_text(instruction, encoding="utf-8", newline="\n")
        auto_patched = True
        # Re-audit deterministically + via LLM once after auto-patch
        ast_missing = [s for s in contract_symbols if s not in instruction]
        re_prompt = f"### instruction.md\n{instruction}\n\n### Hidden Feature Tests\n{test_blobs}"
        re_resp = spec_llm.complete(TRACE_SYSTEM, re_prompt, tag=f"spec_retrace_{task_dir.name}")
        re_data = _extract_json(re_resp.text)
        unstated = list(re_data.get("unstated_checks", []))
        missing_contracts = sorted(set(list(re_data.get("missing_contracts", [])) + [f"AST symbol missing from instruction.md: {s}" for s in ast_missing]))
        trace_data = re_data

    # 2. Blind solve (instruction.md + base source files ONLY, zero tests)
    src_context = "\n\n".join(
        f"### {fp}\n```\n{(base_repo_dir / fp).read_text(encoding='utf-8', errors='replace')[:14000]}\n```"
        for fp in target_files
        if (base_repo_dir / fp).exists()
    )
    solve_prompt = f"### instruction.md\n{instruction}\n\n### Target Source Files\n{src_context}"
    solve_resp = spec_llm.complete(BLIND_SOLVE_SYSTEM, solve_prompt, tag=f"spec_blind_{task_dir.name}")
    solve_data = _extract_json(solve_resp.text)
    edits = [SearchReplaceEdit.model_validate(e) for e in solve_data.get("edits", [])]

    wt = work_dir / f"spec_{task_dir.name}"
    reward_path = work_dir / f"spec_{task_dir.name}.reward.txt"
    reward_path.unlink(missing_ok=True)
    create_worktree(base_repo_dir, wt, base_commit)
    adapter = get_adapter(language=language, repo_dir=base_repo_dir)
    try:
        adapter.setup_env(wt)
        edit_errors = apply_search_replace(wt, edits)
        if edit_errors:
            reward = 0.0
            notes = f"Blind solver SEARCH/REPLACE failed: {edit_errors}"
        else:
            reward = _run_grader(wt, task_dir / "tests", reward_path)
            notes = f"Blind solver graded via Harbor grade.py -> reward={reward}"
    finally:
        remove_worktree(base_repo_dir, wt)

    total_tests = int(trace_data.get("total_feature_tests", 1))
    blind_passed = int(round(reward * total_tests))
    aligned = len(unstated) == 0 and len(missing_contracts) == 0 and reward > 0.0

    return SpecAlignmentReport(
        traced_requirements=int(trace_data.get("traced_requirements", 0)),
        total_feature_tests=total_tests,
        unstated_checks=unstated,
        missing_contracts=missing_contracts,
        auto_patched=auto_patched,
        blind_solver_model=solve_resp.model,
        blind_feature_passed=blind_passed,
        blind_feature_total=total_tests,
        blind_regression_passed=reward > 0.0,
        aligned=aligned,
        notes=notes,
    )
