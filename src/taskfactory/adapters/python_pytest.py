"""Python + pytest adapter powered by tree-sitter AST extraction and mutation."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

import tree_sitter_python as tspython
from tree_sitter import Language as TSLLanguage, Node, Parser

from taskfactory.adapters.base import MutantSpec, RepoAdapter
from taskfactory.models import Language, Subsystem, SymbolInfo, TestRunResult

_PY_LANG = TSLLanguage(tspython.language())


def _parser() -> Parser:
    return Parser(_PY_LANG)


def _node_text(node: Node, src: bytes) -> str:
    return src[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


class PythonPytestAdapter(RepoAdapter):
    language = Language.PYTHON
    test_runner = "pytest"

    def detect(self, repo_dir: Path) -> bool:
        return (repo_dir / "pyproject.toml").exists() or (repo_dir / "setup.py").exists() or any(
            repo_dir.glob("src/**/*.py")
        )

    def extract_subsystems(
        self,
        repo_dir: Path,
        source_roots: tuple[str, ...] | None = None,
        test_roots: tuple[str, ...] | None = None,
    ) -> list[Subsystem]:
        roots = source_roots or (("src",) if (repo_dir / "src").exists() else (".",))
        t_roots = test_roots or (("tests",) if (repo_dir / "tests").exists() else (".",))

        all_test_files = []
        for tr in t_roots:
            tr_path = repo_dir / tr
            if tr_path.exists():
                for tf in sorted(tr_path.rglob("test_*.py")):
                    all_test_files.append(tf.relative_to(repo_dir).as_posix())

        by_sub: dict[str, Subsystem] = {}
        parser = _parser()

        for sr in roots:
            sr_path = repo_dir / sr
            if not sr_path.exists():
                continue
            for py_file in sorted(sr_path.rglob("*.py")):
                rel = py_file.relative_to(repo_dir).as_posix()
                if "/tests/" in f"/{rel}/" or py_file.name.startswith("test_"):
                    continue
                sub_name = py_file.stem if py_file.stem != "__init__" else py_file.parent.name
                sub = by_sub.setdefault(sub_name, Subsystem(name=sub_name, files=[]))
                sub.files.append(rel)

                src_bytes = py_file.read_bytes()
                tree = parser.parse(src_bytes)
                symbols, imports = self._extract_file_ast(tree.root_node, src_bytes, rel)
                sub.symbols.extend(symbols)
                for imp in imports:
                    if imp not in sub.imports:
                        sub.imports.append(imp)

                matching_tests = [
                    tf for tf in all_test_files
                    if sub_name in Path(tf).stem or Path(tf).stem.endswith(f"_{sub_name}")
                ]
                for mt in matching_tests:
                    if mt not in sub.test_files:
                        sub.test_files.append(mt)

        return [s for s in by_sub.values() if s.symbols or s.files]

    def _extract_file_ast(
        self, root: Node, src: bytes, file_path: str
    ) -> tuple[list[SymbolInfo], list[str]]:
        symbols: list[SymbolInfo] = []
        imports: list[str] = []

        def walk(node: Node, class_prefix: str = "") -> None:
            if node.type in ("import_statement", "import_from_statement"):
                imports.append(_node_text(node, src).strip())
                return
            if node.type == "class_definition":
                name_node = node.child_by_field_name("name")
                cname = _node_text(name_node, src) if name_node else "<class>"
                if not cname.startswith("_"):
                    header = _node_text(node, src).splitlines()[0]
                    symbols.append(
                        SymbolInfo(
                            name=cname,
                            kind="class",
                            file_path=file_path,
                            start_line=node.start_point[0] + 1,
                            end_line=node.end_point[0] + 1,
                            signature=header.rstrip(":"),
                            docstring=self._extract_docstring(node, src),
                        )
                    )
                body = node.child_by_field_name("body")
                if body:
                    for ch in body.children:
                        walk(ch, class_prefix=f"{cname}.")
                return
            if node.type == "function_definition":
                name_node = node.child_by_field_name("name")
                fname = _node_text(name_node, src) if name_node else "<fn>"
                if not fname.startswith("_") or fname in ("__init__", "__call__"):
                    params_node = node.child_by_field_name("parameters")
                    ret_node = node.child_by_field_name("return_type")
                    sig = f"def {class_prefix}{fname}{_node_text(params_node, src) if params_node else '()'}"
                    if ret_node:
                        sig += f" -> {_node_text(ret_node, src)}"
                    symbols.append(
                        SymbolInfo(
                            name=f"{class_prefix}{fname}",
                            kind="method" if class_prefix else "function",
                            file_path=file_path,
                            start_line=node.start_point[0] + 1,
                            end_line=node.end_point[0] + 1,
                            signature=sig,
                            docstring=self._extract_docstring(node, src),
                        )
                    )
                return
            for ch in node.children:
                walk(ch, class_prefix)

        walk(root)
        return symbols, imports

    def _extract_docstring(self, def_node: Node, src: bytes) -> str:
        body = def_node.child_by_field_name("body")
        if not body or not body.children:
            return ""
        first = body.children[0]
        if first.type == "expression_statement" and first.children:
            expr = first.children[0]
            if expr.type == "string":
                raw = _node_text(expr, src).strip().strip('"\'')
                return raw.splitlines()[0][:180]
        return ""

    def setup_env(self, work_dir: Path) -> None:
        # Pure-Python repos with src/ layout run directly via PYTHONPATH without slow pip installs.
        return

    def run_tests(
        self,
        work_dir: Path,
        test_targets: list[str] | None = None,
        timeout_sec: int = 120,
    ) -> TestRunResult:
        work_dir = work_dir.resolve()
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        python_paths = [str(work_dir / "src")] if (work_dir / "src").exists() else [str(work_dir)]
        if env.get("PYTHONPATH"):
            python_paths.append(env["PYTHONPATH"])
        env["PYTHONPATH"] = os.pathsep.join(python_paths)

        cmd = [
            sys.executable,
            "-m",
            "pytest",
            "-v",
            "--tb=short",
            "-rN",
            "-W",
            "ignore::pytest.PytestRemovedIn10Warning",
            f"--rootdir={work_dir}",
        ]
        if test_targets:
            cmd.extend(test_targets)

        started = time.perf_counter()
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(work_dir),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec,
            )
            elapsed = time.perf_counter() - started
            output = proc.stdout + "\n" + proc.stderr
        except subprocess.TimeoutExpired as exc:
            elapsed = time.perf_counter() - started
            return TestRunResult(
                passed=False,
                exit_code=124,
                duration_sec=elapsed,
                output_tail=f"TIMEOUT after {timeout_sec}s\n{exc.stdout or ''}",
            )

        passed_ids, failed_ids = self._parse_pytest_verbose(output)
        total = len(passed_ids) + len(failed_ids)
        if total == 0:
            total, passed_cnt, failed_cnt = self._parse_pytest_summary(output)
        else:
            passed_cnt = len(passed_ids)
            failed_cnt = len(failed_ids)

        return TestRunResult(
            passed=proc.returncode == 0 and total > 0 and failed_cnt == 0,
            exit_code=proc.returncode,
            total=total,
            passed_count=passed_cnt,
            failed_count=failed_cnt,
            passed_ids=passed_ids,
            failed_ids=failed_ids,
            duration_sec=round(elapsed, 3),
            output_tail="\n".join(output.splitlines()[-40:]),
        )

    @staticmethod
    def _parse_pytest_verbose(output: str) -> tuple[list[str], list[str]]:
        passed_ids: list[str] = []
        failed_ids: list[str] = []
        pattern = re.compile(r"^(\S+::.+?)\s+(PASSED|FAILED|ERROR)\b")
        for line in output.splitlines():
            m = pattern.match(line.strip())
            if not m:
                continue
            tid, status = m.group(1), m.group(2)
            if status == "PASSED":
                passed_ids.append(tid)
            else:
                failed_ids.append(tid)
        return passed_ids, failed_ids

    @staticmethod
    def _parse_pytest_summary(output: str) -> tuple[int, int, int]:
        passed_m = re.search(r"(\d+)\s+passed", output)
        failed_m = re.search(r"(\d+)\s+failed", output)
        error_m = re.search(r"(\d+)\s+error", output)
        p = int(passed_m.group(1)) if passed_m else 0
        f = (int(failed_m.group(1)) if failed_m else 0) + (int(error_m.group(1)) if error_m else 0)
        return p + f, p, f

    def generate_mutants(
        self,
        repo_dir: Path,
        touched_files: dict[str, set[int]],
        max_mutants_per_file: int = 20,
    ) -> list[MutantSpec]:
        parser = _parser()
        mutants: list[MutantSpec] = []
        counter = 0

        cmp_swaps = {"==": "!=", "!=": "==", "<": "<=", "<=": "<", ">": ">=", ">=": ">", "in": "not in", "not in": "in", "is": "is not", "is not": "is"}
        bool_swaps = {"and": "or", "or": "and"}
        arith_swaps = {"+": "-", "-": "+", "*": "//"}

        for rel_path, lines in touched_files.items():
            full_path = repo_dir / rel_path
            if not full_path.exists() or not rel_path.endswith(".py"):
                continue
            src_bytes = full_path.read_bytes()
            src_text = src_bytes.decode("utf-8", errors="replace")
            tree = parser.parse(src_bytes)
            file_mutants = 0

            def visit(node: Node) -> None:
                nonlocal counter, file_mutants
                if file_mutants >= max_mutants_per_file:
                    return
                start_line = node.start_point[0] + 1
                end_line = node.end_point[0] + 1
                if not any(start_line <= ln <= end_line for ln in lines):
                    return

                replacement: tuple[str, str, int, int, str] | None = None

                if node.type == "comparison_operator":
                    for ch in node.children:
                        tok = _node_text(ch, src_bytes)
                        if tok in cmp_swaps:
                            replacement = (
                                "cmp_flip",
                                f"{tok} -> {cmp_swaps[tok]}",
                                ch.start_byte,
                                ch.end_byte,
                                cmp_swaps[tok],
                            )
                            break
                elif node.type == "boolean_operator":
                    op_node = node.child_by_field_name("operator")
                    if op_node:
                        tok = _node_text(op_node, src_bytes)
                        if tok in bool_swaps:
                            replacement = (
                                "bool_op_swap",
                                f"{tok} -> {bool_swaps[tok]}",
                                op_node.start_byte,
                                op_node.end_byte,
                                bool_swaps[tok],
                            )
                elif node.type == "binary_operator":
                    op_node = node.child_by_field_name("operator")
                    if op_node:
                        tok = _node_text(op_node, src_bytes)
                        if tok in arith_swaps:
                            replacement = (
                                "arith_swap",
                                f"{tok} -> {arith_swaps[tok]}",
                                op_node.start_byte,
                                op_node.end_byte,
                                arith_swaps[tok],
                            )
                elif node.type == "not_operator":
                    arg = node.child_by_field_name("argument")
                    if arg and node.start_point[0] + 1 in lines:
                        replacement = (
                            "unary_not_remove",
                            "not <expr> -> <expr>",
                            node.start_byte,
                            node.end_byte,
                            _node_text(arg, src_bytes),
                        )
                elif node.type == "integer" and node.start_point[0] + 1 in lines:
                    cur = _node_text(node, src_bytes)
                    if cur in ("0", "1"):
                        nxt = "1" if cur == "0" else "0"
                        replacement = ("int_boundary", f"{cur} -> {nxt}", node.start_byte, node.end_byte, nxt)
                elif node.type in ("true", "false"):
                    cur = _node_text(node, src_bytes)
                    nxt = "False" if cur == "True" else "True"
                    replacement = ("bool_const_flip", f"{cur} -> {nxt}", node.start_byte, node.end_byte, nxt)
                elif node.type == "if_statement":
                    cond = node.child_by_field_name("condition")
                    if cond and cond.start_point[0] + 1 in lines:
                        replacement = (
                            "guard_false",
                            "if <cond> -> if False",
                            cond.start_byte,
                            cond.end_byte,
                            "False",
                        )
                elif node.type == "return_statement" and node.start_point[0] + 1 in lines:
                    if len(node.children) > 1 and _node_text(node.children[1], src_bytes) != "None":
                        replacement = (
                            "return_none",
                            "return <expr> -> return None",
                            node.start_byte,
                            node.end_byte,
                            "return None",
                        )

                if replacement:
                    op_name, desc, s_byte, e_byte, rep = replacement
                    mutated_bytes = src_bytes[:s_byte] + rep.encode("utf-8") + src_bytes[e_byte:]
                    mutated_text = mutated_bytes.decode("utf-8", errors="replace")
                    if mutated_text != src_text:
                        counter += 1
                        file_mutants += 1
                        mutants.append(
                            MutantSpec(
                                mutant_id=f"mut_{counter:03d}",
                                file_path=rel_path,
                                line=start_line,
                                operator=op_name,
                                description=desc,
                                mutated_content=mutated_text,
                            )
                        )

                for ch in node.children:
                    visit(ch)

            visit(tree.root_node)

        return mutants

    def render_dockerfile(self, repo_url: str, base_commit: str) -> str:
        return (
            "FROM python:3.11-slim\n"
            "RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*\n"
            "WORKDIR /app\n"
            f"RUN git init -q /app && cd /app && git remote add origin {repo_url} \\\n"
            f"    && git fetch --depth 1 origin {base_commit} && git checkout -q FETCH_HEAD \\\n"
            "    && git reflog expire --expire=now --all && git gc --prune=now -q\n"
            "RUN pip install --no-cache-dir -e . pytest==8.3.5\n"
            "ENV PYTHONDONTWRITEBYTECODE=1\n"
        )
