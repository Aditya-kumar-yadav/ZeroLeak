"""Unit tests for Python and TypeScript tree-sitter subsystem extraction and AST mutation."""

from __future__ import annotations

from taskfactory.adapters.python_pytest import PythonPytestAdapter
from taskfactory.adapters.ts_vitest import TypeScriptVitestAdapter


def test_python_adapter_extracts_and_mutates(tmp_path):
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    src_file = tmp_path / "src" / "pkg" / "calc.py"
    src_file.write_text(
        "def clamp(x: int, limit: int) -> int:\n"
        "    if x > limit:\n"
        "        return limit\n"
        "    return x + 0\n",
        encoding="utf-8",
    )
    (tmp_path / "tests" / "test_calc.py").write_text("def test_ok(): pass\n", encoding="utf-8")

    adapter = PythonPytestAdapter()
    subs = adapter.extract_subsystems(tmp_path, source_roots=("src/pkg",), test_roots=("tests",))
    assert len(subs) == 1
    assert subs[0].symbols[0].name == "clamp"
    assert "tests/test_calc.py" in subs[0].test_files

    mutants = adapter.generate_mutants(tmp_path, {"src/pkg/calc.py": {2, 3, 4}})
    ops = {m.operator for m in mutants}
    assert "cmp_flip" in ops
    assert "guard_false" in ops
    assert "return_none" in ops


def test_typescript_adapter_extracts_and_mutates(tmp_path):
    (tmp_path / "src" / "__tests__").mkdir(parents=True)
    (tmp_path / "package.json").write_text('{"name": "demo"}', encoding="utf-8")
    ts_file = tmp_path / "src" / "parser.ts"
    ts_file.write_text(
        "export function isPositive(n: number): boolean {\n"
        "  if (n > 0) {\n"
        "    return true;\n"
        "  }\n"
        "  return false;\n"
        "}\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "__tests__" / "parser.test.ts").write_text("", encoding="utf-8")

    adapter = TypeScriptVitestAdapter()
    assert adapter.detect(tmp_path)
    subs = adapter.extract_subsystems(tmp_path, source_roots=("src",), test_roots=("src/__tests__",))
    assert len(subs) == 1
    assert subs[0].symbols[0].name == "isPositive"

    mutants = adapter.generate_mutants(tmp_path, {"src/parser.ts": {2, 3, 5}})
    ops = {m.operator for m in mutants}
    assert "bin_op_swap" in ops
    assert "bool_flip" in ops
