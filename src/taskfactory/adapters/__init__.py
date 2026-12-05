"""Adapter registry for multi-language repository support."""

from __future__ import annotations

from pathlib import Path

from taskfactory.adapters.base import RepoAdapter
from taskfactory.adapters.python_pytest import PythonPytestAdapter
from taskfactory.adapters.ts_vitest import TypeScriptVitestAdapter
from taskfactory.models import Language

_ADAPTERS: dict[Language, RepoAdapter] = {
    Language.PYTHON: PythonPytestAdapter(),
    Language.TYPESCRIPT: TypeScriptVitestAdapter(),
}


def get_adapter(language: Language | None = None, repo_dir: Path | None = None) -> RepoAdapter:
    if language is not None:
        return _ADAPTERS[language]
    if repo_dir is not None:
        for adapter in _ADAPTERS.values():
            if adapter.detect(repo_dir):
                return adapter
    raise ValueError(f"Could not resolve RepoAdapter for language={language}, repo_dir={repo_dir}")
