"""Abstract RepoAdapter contract for multi-language task synthesis & validation."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from taskfactory.models import Language, Subsystem, TestRunResult


@dataclass(frozen=True)
class MutantSpec:
    mutant_id: str
    file_path: str
    line: int
    operator: str
    description: str
    mutated_content: str


class RepoAdapter(ABC):
    """Language- and test-runner-specific adapter behind one uniform factory interface."""

    language: Language
    test_runner: str

    @abstractmethod
    def detect(self, repo_dir: Path) -> bool:
        """Return True if this adapter matches the repository layout."""

    @abstractmethod
    def extract_subsystems(
        self,
        repo_dir: Path,
        source_roots: tuple[str, ...] | None = None,
        test_roots: tuple[str, ...] | None = None,
    ) -> list[Subsystem]:
        """Parse ASTs to extract subsystems, public symbols, and mapped test files."""

    @abstractmethod
    def setup_env(self, work_dir: Path) -> None:
        """Prepare isolated local execution dependencies if needed."""

    @abstractmethod
    def run_tests(
        self,
        work_dir: Path,
        test_targets: list[str] | None = None,
        timeout_sec: int = 120,
    ) -> TestRunResult:
        """Execute full baseline suite or targeted test files/IDs."""

    @abstractmethod
    def generate_mutants(
        self,
        repo_dir: Path,
        touched_files: dict[str, set[int]],
        max_mutants_per_file: int = 20,
    ) -> list[MutantSpec]:
        """Generate syntax-valid AST mutants on lines touched by the reference patch."""

    @abstractmethod
    def render_dockerfile(self, repo_url: str, base_commit: str) -> str:
        """Emit an offline-ready Harbor environment/Dockerfile for this ecosystem."""
