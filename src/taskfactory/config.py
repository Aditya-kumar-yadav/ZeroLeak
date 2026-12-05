"""Configuration presets and validation constants."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from taskfactory.models import Language


@dataclass(frozen=True)
class RepoPreset:
    name: str
    repo_url: str
    base_ref: str
    base_commit: str
    language: Language
    test_runner: str
    license_id: str
    source_roots: tuple[str, ...]
    test_roots: tuple[str, ...]


REPO_PRESETS: dict[str, RepoPreset] = {
    "click": RepoPreset(
        name="pallets/click",
        repo_url="https://github.com/pallets/click.git",
        base_ref="8.1.7",
        base_commit="874ca2bc1c30d93a4ac6e36a15ed685eafe89097",
        language=Language.PYTHON,
        test_runner="pytest",
        license_id="BSD-3-Clause",
        source_roots=("src/click",),
        test_roots=("tests",),
    ),
    "zod": RepoPreset(
        name="colinhacks/zod",
        repo_url="https://github.com/colinhacks/zod.git",
        base_ref="v3.23.8",
        base_commit="ca42965df46b2f7e2747db29c40a26bcb32a51d5",
        language=Language.TYPESCRIPT,
        test_runner="vitest",
        license_id="MIT",
        source_roots=("src",),
        test_roots=("src/__tests__",),
    ),
}

DEFAULT_MUTATION_THRESHOLD = 0.85
DEFAULT_F2P_STABILITY_RUNS = 3
DEFAULT_MAX_REPAIR_ATTEMPTS = 3
DEFAULT_MIN_NOVELTY_SIMILARITY_MAX = 0.78

# (max_files_touched, max_changed_loc) per difficulty tier
DIFF_BUDGETS: dict[str, tuple[int, int]] = {
    "easy": (2, 40),
    "medium": (4, 120),
    "hard": (6, 250),
}

PROTECTED_TAMPER_PATHS: tuple[str, ...] = (
    "tests/",
    "test/",
    "src/__tests__/",
    "conftest.py",
    "pytest.ini",
    "pyproject.toml",
    "setup.cfg",
    "tox.ini",
    "vitest.config.ts",
    "vitest.config.mts",
    "vitest.config.js",
    "configs/vitest.config.ts",
    "jest.config.ts",
    "jest.config.js",
    "package.json",
    "package-lock.json",
    ".github/",
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEMPLATES_DIR = PROJECT_ROOT / "templates"
