"""TypeScript + Vitest adapter powered by tree-sitter AST extraction and mutation."""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path

import tree_sitter_typescript as tstypescript
from tree_sitter import Language as TSLLanguage, Node, Parser

from taskfactory.adapters.base import MutantSpec, RepoAdapter
from taskfactory.models import Language, Subsystem, SymbolInfo, TestRunResult

_TS_LANG = TSLLanguage(tstypescript.language_typescript())


def _parser() -> Parser:
    return Parser(_TS_LANG)


def _node_text(node: Node, src: bytes) -> str:
    return src[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


class TypeScriptVitestAdapter(RepoAdapter):
    language = Language.TYPESCRIPT
    test_runner = "vitest"

    def detect(self, repo_dir: Path) -> bool:
        return (repo_dir / "package.json").exists() and (
            (repo_dir / "tsconfig.json").exists() or any(repo_dir.glob("src/**/*.ts"))
        )

    def extract_subsystems(
        self,
        repo_dir: Path,
        source_roots: tuple[str, ...] | None = None,
        test_roots: tuple[str, ...] | None = None,
    ) -> list[Subsystem]:
        roots = source_roots or (("src",) if (repo_dir / "src").exists() else (".",))
        t_roots = test_roots or (("src/__tests__", "tests") if (repo_dir / "src/__tests__").exists() else ("tests",))

        all_test_files: list[str] = []
        for tr in t_roots:
            tr_path = repo_dir / tr
            if tr_path.exists():
                for tf in sorted(tr_path.rglob("*.test.ts")):
                    all_test_files.append(tf.relative_to(repo_dir).as_posix())

        by_sub: dict[str, Subsystem] = {}
        parser = _parser()

        for sr in roots:
            sr_path = repo_dir / sr
            if not sr_path.exists():
                continue
            for ts_file in sorted(sr_path.rglob("*.ts")):
                rel = ts_file.relative_to(repo_dir).as_posix()
                if "__tests__" in rel or ts_file.name.endswith((".test.ts", ".spec.ts", ".d.ts")):
                    continue
                sub_name = ts_file.stem if ts_file.stem != "index" else ts_file.parent.name
                sub = by_sub.setdefault(sub_name, Subsystem(name=sub_name, files=[]))
                sub.files.append(rel)

                src_bytes = ts_file.read_bytes()
                tree = parser.parse(src_bytes)
                symbols, imports = self._extract_file_ast(tree.root_node, src_bytes, rel)
                sub.symbols.extend(symbols)
                for imp in imports:
                    if imp not in sub.imports:
                        sub.imports.append(imp)

                matching_tests = [tf for tf in all_test_files if sub_name.lower() in Path(tf).stem.lower()]
                for mt in matching_tests:
                    if mt not in sub.test_files:
                        sub.test_files.append(mt)

        return [s for s in by_sub.values() if s.symbols or s.files]

    def _extract_file_ast(
        self, root: Node, src: bytes, file_path: str
    ) -> tuple[list[SymbolInfo], list[str]]:
        symbols: list[SymbolInfo] = []
        imports: list[str] = []

        def walk(node: Node) -> None:
            if node.type == "import_statement":
                imports.append(_node_text(node, src).strip())
                return
            if node.type in ("function_declaration", "class_declaration", "interface_declaration", "type_alias_declaration"):
                name_node = node.child_by_field_name("name")
                name = _node_text(name_node, src) if name_node else "<anon>"
                kind_map = {
                    "function_declaration": "function",
                    "class_declaration": "class",
                    "interface_declaration": "interface",
                    "type_alias_declaration": "type",
                }
                header = _node_text(node, src).splitlines()[0][:140]
                symbols.append(
                    SymbolInfo(
                        name=name,
                        kind=kind_map[node.type],  # type: ignore[arg-type]
                        file_path=file_path,
                        start_line=node.start_point[0] + 1,
                        end_line=node.end_point[0] + 1,
                        signature=header.rstrip("{").strip(),
                    )
                )
            for ch in node.children:
                walk(ch)

        walk(root)
        return symbols, imports

    def setup_env(self, work_dir: Path) -> None:
        if not (work_dir / "node_modules").exists() and (work_dir / "package.json").exists():
            subprocess.run(
                ["npm", "ci", "--silent", "--ignore-scripts"] if (work_dir / "package-lock.json").exists() else ["npm", "install", "--silent", "--ignore-scripts"],
                cwd=str(work_dir),
                shell=(os.name == "nt"),
                check=True,
            )

    def run_tests(
        self,
        work_dir: Path,
        test_targets: list[str] | None = None,
        timeout_sec: int = 120,
    ) -> TestRunResult:
        work_dir = work_dir.resolve()
        cmd = ["npx", "--no-install", "vitest", "run", "--reporter=json"]
        if (work_dir / "configs" / "vitest.config.ts").exists() and not (work_dir / "vitest.config.ts").exists():
            cmd.extend(["--config", "configs/vitest.config.ts"])
        if test_targets:
            cmd.extend(test_targets)

        started = time.perf_counter()
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(work_dir),
                shell=(os.name == "nt"),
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

        passed_ids, failed_ids = self._parse_vitest_json(proc.stdout)
        total = len(passed_ids) + len(failed_ids)
        return TestRunResult(
            passed=proc.returncode == 0 and total > 0 and len(failed_ids) == 0,
            exit_code=proc.returncode,
            total=total,
            passed_count=len(passed_ids),
            failed_count=len(failed_ids),
            passed_ids=passed_ids,
            failed_ids=failed_ids,
            duration_sec=round(elapsed, 3),
            output_tail="\n".join(output.splitlines()[-40:]),
        )

    @staticmethod
    def _parse_vitest_json(stdout: str) -> tuple[list[str], list[str]]:
        passed_ids: list[str] = []
        failed_ids: list[str] = []
        match = re.search(r"\{.*\"testResults\".*\}", stdout, flags=re.DOTALL)
        if not match:
            return passed_ids, failed_ids
        try:
            payload = json.loads(match.group(0))
        except json.JSONDecodeError:
            return passed_ids, failed_ids
        for suite in payload.get("testResults", []):
            file_name = Path(suite.get("name", "suite")).name
            for assertion in suite.get("assertionResults", []):
                tid = f"{file_name}::{assertion.get('fullName', assertion.get('title', 'test'))}"
                if assertion.get("status") == "passed":
                    passed_ids.append(tid)
                elif assertion.get("status") == "failed":
                    failed_ids.append(tid)
        return passed_ids, failed_ids

    def generate_mutants(
        self,
        repo_dir: Path,
        touched_files: dict[str, set[int]],
        max_mutants_per_file: int = 20,
    ) -> list[MutantSpec]:
        parser = _parser()
        mutants: list[MutantSpec] = []
        counter = 0

        bin_swaps = {"===": "!==", "!==": "===", "==": "!=", "!=": "==", "<": "<=", "<=": "<", ">": ">=", ">=": ">", "&&": "||", "||": "&&", "+": "-", "-": "+"}

        for rel_path, lines in touched_files.items():
            full_path = repo_dir / rel_path
            if not full_path.exists() or not rel_path.endswith(".ts"):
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

                if node.type == "binary_expression":
                    op_node = node.child_by_field_name("operator")
                    if op_node:
                        tok = _node_text(op_node, src_bytes)
                        if tok in bin_swaps:
                            replacement = (
                                "bin_op_swap",
                                f"{tok} -> {bin_swaps[tok]}",
                                op_node.start_byte,
                                op_node.end_byte,
                                bin_swaps[tok],
                            )
                elif node.type == "unary_expression":
                    op_child = node.children[0] if node.children else None
                    arg_child = node.children[1] if len(node.children) > 1 else None
                    if op_child and arg_child and _node_text(op_child, src_bytes) == "!" and node.start_point[0] + 1 in lines:
                        replacement = (
                            "unary_not_remove",
                            "!<expr> -> <expr>",
                            node.start_byte,
                            node.end_byte,
                            _node_text(arg_child, src_bytes),
                        )
                elif node.type == "number" and node.start_point[0] + 1 in lines:
                    cur = _node_text(node, src_bytes)
                    if cur in ("0", "1"):
                        nxt = "1" if cur == "0" else "0"
                        replacement = ("num_boundary", f"{cur} -> {nxt}", node.start_byte, node.end_byte, nxt)
                elif node.type == "return_statement" and node.start_point[0] + 1 in lines:
                    if len(node.children) > 1 and _node_text(node.children[1], src_bytes) not in ("undefined", ";"):
                        replacement = ("return_undefined", "return <expr> -> return undefined;", node.start_byte, node.end_byte, "return undefined;")
                elif node.type in ("true", "false"):
                    cur = _node_text(node, src_bytes)
                    nxt = "false" if cur == "true" else "true"
                    replacement = ("bool_flip", f"{cur} -> {nxt}", node.start_byte, node.end_byte, nxt)
                elif node.type == "if_statement":
                    cond = node.child_by_field_name("condition")
                    if cond and cond.start_point[0] + 1 in lines:
                        replacement = ("guard_false", "if (cond) -> if (false)", cond.start_byte, cond.end_byte, "(false)")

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
            "FROM node:20-slim\n"
            "RUN apt-get update && apt-get install -y --no-install-recommends git python3 && rm -rf /var/lib/apt/lists/*\n"
            "WORKDIR /app\n"
            f"RUN git init -q /app && cd /app && git remote add origin {repo_url} \\\n"
            f"    && git fetch --depth 1 origin {base_commit} && git checkout -q FETCH_HEAD \\\n"
            "    && git reflog expire --expire=now --all && git gc --prune=now -q\n"
            "RUN npm ci --silent || npm install --silent\n"
        )
