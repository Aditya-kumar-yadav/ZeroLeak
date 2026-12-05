"""Unit tests for tamper-proof patch filtering in templates/harbor/grade.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from taskfactory.config import TEMPLATES_DIR


def _load_grade_module():
    spec = importlib.util.spec_from_file_location("harbor_grade", TEMPLATES_DIR / "harbor" / "grade.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_filter_patch_strips_protected_paths():
    grade = _load_grade_module()
    patch = (
        "diff --git a/src/app.py b/src/app.py\n"
        "--- a/src/app.py\n"
        "+++ b/src/app.py\n"
        "@@ -1 +1 @@\n"
        "-x = 1\n"
        "+x = 2\n"
        "diff --git a/conftest.py b/conftest.py\n"
        "new file mode 100644\n"
        "--- /dev/null\n"
        "+++ b/conftest.py\n"
        "@@ -0,0 +1 @@\n"
        "+cheat = True\n"
        "diff --git a/tests/test_feat.py b/tests/test_feat.py\n"
        "--- a/tests/test_feat.py\n"
        "+++ b/tests/test_feat.py\n"
        "@@ -1 +1 @@\n"
        "-assert False\n"
        "+assert True\n"
    )
    filtered = grade.filter_patch(patch)
    assert "src/app.py" in filtered
    assert "conftest.py" not in filtered
    assert "tests/test_feat.py" not in filtered


def test_verify_protected_hashes_detects_tamper(tmp_path):
    grade = _load_grade_module()
    cfg = tmp_path / "pyproject.toml"
    cfg.write_text("[project]\nname = 'demo'\n", encoding="utf-8")
    expected = {"pyproject.toml": grade.sha256_file(cfg)}

    assert grade.verify_protected_hashes(tmp_path, expected) is True
    cfg.write_text("[project]\nname = 'hijacked'\n", encoding="utf-8")
    assert grade.verify_protected_hashes(tmp_path, expected) is False


def test_build_sanitized_env_strips_hijack_vars(tmp_path, monkeypatch):
    grade = _load_grade_module()
    monkeypatch.setenv("PYTEST_ADDOPTS", "-k skip")
    monkeypatch.setenv("VITEST_SKIP", "1")
    monkeypatch.setenv("SKIP_TESTS", "1")
    monkeypatch.setenv("CI", "true")
    env = grade.build_sanitized_env(tmp_path)
    assert "PYTEST_ADDOPTS" not in env
    assert "VITEST_SKIP" not in env
    assert "SKIP_TESTS" not in env
    assert "CI" not in env
    assert env["HARBOR_OFFLINE"] == "1"


def test_diff_locality_measure_patch_stats():
    from taskfactory.config import PROTECTED_TAMPER_PATHS
    from taskfactory.git_utils import measure_patch_stats

    clean_patch = (
        "diff --git a/src/app.py b/src/app.py\n"
        "--- a/src/app.py\n"
        "+++ b/src/app.py\n"
        "@@ -1,2 +1,4 @@\n"
        " def f():\n"
        "+    x = 1\n"
        "+    return x\n"
        "-    return 0\n"
    )
    st = measure_patch_stats(clean_patch, PROTECTED_TAMPER_PATHS)
    assert st.files_touched == 1
    assert st.added_lines == 2
    assert st.deleted_lines == 1
    assert st.total_loc == 3
    assert st.touches_protected is False

    bad_patch = clean_patch + (
        "diff --git a/tests/test_a.py b/tests/test_a.py\n"
        "--- a/tests/test_a.py\n"
        "+++ b/tests/test_a.py\n"
        "@@ -1 +1 @@\n"
        "+assert True\n"
    )
    st_bad = measure_patch_stats(bad_patch, PROTECTED_TAMPER_PATHS)
    assert st_bad.touches_protected is True
