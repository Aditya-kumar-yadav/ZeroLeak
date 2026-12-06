"""Git repository cloning, isolated worktree management, and patch helpers."""

from __future__ import annotations

from dataclasses import dataclass
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


@dataclass(frozen=True)
class PatchStats:
    files_touched: int
    added_lines: int
    deleted_lines: int
    total_loc: int
    file_paths: list[str]
    touches_protected: bool


def _run_git(args: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed ({proc.returncode}): {proc.stderr.strip()}")
    return proc


def ensure_cloned(repo_url: str, dest_dir: Path, commit_sha: str | None = None) -> Path:
    """Clone repo_url into dest_dir if missing and checkout commit_sha."""
    if not (dest_dir / ".git").exists():
        dest_dir.parent.mkdir(parents=True, exist_ok=True)
        _run_git(["clone", "--quiet", repo_url, str(dest_dir)])
    if commit_sha:
        chk = _run_git(["cat-file", "-e", f"{commit_sha}^{{commit}}"], cwd=dest_dir, check=False)
        if chk.returncode != 0:
            _run_git(["fetch", "--all", "--tags", "--quiet"], cwd=dest_dir)
        _run_git(["checkout", "--force", "--quiet", commit_sha], cwd=dest_dir)
        _run_git(["clean", "-fdx", "-q"], cwd=dest_dir)
    return dest_dir


def head_commit(repo_dir: Path) -> str:
    return _run_git(["rev-parse", "HEAD"], cwd=repo_dir).stdout.strip()


def create_worktree(base_repo: Path, worktree_dir: Path, commit_sha: str) -> Path:
    """Create a clean detached git worktree at commit_sha (linking node_modules if present)."""
    base_repo = base_repo.resolve()
    worktree_dir = worktree_dir.resolve()
    if worktree_dir.exists():
        remove_worktree(base_repo, worktree_dir)
    worktree_dir.parent.mkdir(parents=True, exist_ok=True)
    _run_git(["worktree", "add", "--detach", "--force", str(worktree_dir), commit_sha], cwd=base_repo)
    base_nm = base_repo / "node_modules"
    wt_nm = worktree_dir / "node_modules"
    if base_nm.exists() and not wt_nm.exists():
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(wt_nm), str(base_nm)], capture_output=True, check=False)
        else:
            os.symlink(base_nm, wt_nm, target_is_directory=True)
    return worktree_dir


def remove_worktree(base_repo: Path, worktree_dir: Path) -> None:
    base_repo = base_repo.resolve()
    worktree_dir = worktree_dir.resolve()
    wt_nm = worktree_dir / "node_modules"
    if wt_nm.exists() or wt_nm.is_symlink():
        try:
            if os.name == "nt":
                subprocess.run(["cmd", "/c", "rmdir", str(wt_nm)], capture_output=True, check=False)
            else:
                wt_nm.unlink(missing_ok=True)
        except OSError:
            pass
    if (base_repo / ".git").exists():
        _run_git(["worktree", "remove", "--force", str(worktree_dir)], cwd=base_repo, check=False)
    if worktree_dir.exists():
        shutil.rmtree(worktree_dir, ignore_errors=True)


def git_diff(repo_dir: Path, base_commit: str = "HEAD", paths: list[str] | None = None) -> str:
    """Compute unified diff restricted to target paths when provided (ignoring untracked lockfiles/caches)."""
    if paths:
        unique_paths = sorted(set(paths))
        _run_git(["add", "-N", "--", *unique_paths], cwd=repo_dir, check=False)
        proc = _run_git(["diff", "--binary", base_commit, "--", *unique_paths], cwd=repo_dir)
    else:
        _run_git(["add", "-N", "."], cwd=repo_dir, check=False)
        proc = _run_git(["diff", "--binary", base_commit], cwd=repo_dir)
    return proc.stdout.replace("\r\n", "\n")


def apply_patch(repo_dir: Path, patch_text: str) -> None:
    """Apply a unified diff patch cleanly to repo_dir."""
    if not patch_text.strip():
        return
    with tempfile.NamedTemporaryFile("w", suffix=".patch", delete=False, encoding="utf-8", newline="\n") as tmp:
        tmp.write(patch_text)
        tmp_path = Path(tmp.name)
    try:
        _run_git(["apply", "--whitespace=nowarn", str(tmp_path)], cwd=repo_dir)
    finally:
        tmp_path.unlink(missing_ok=True)


def parse_touched_lines(patch_text: str) -> dict[str, set[int]]:
    """Return mapping of file_path -> added/modified 1-based line numbers from a unified diff."""
    touched: dict[str, set[int]] = {}
    current_file: str | None = None
    cur_line = 0
    for raw_line in patch_text.splitlines():
        if raw_line.startswith("+++ b/"):
            current_file = raw_line[6:].strip()
            touched.setdefault(current_file, set())
        elif raw_line.startswith("@@ ") and current_file:
            # Example: @@ -10,4 +12,7 @@
            plus_part = raw_line.split("+")[1].split(" ")[0]
            start_str = plus_part.split(",")[0]
            cur_line = int(start_str)
        elif current_file and raw_line.startswith("+") and not raw_line.startswith("+++"):
            touched[current_file].add(cur_line)
            cur_line += 1
        elif current_file and not raw_line.startswith("-") and not raw_line.startswith("\\"):
            cur_line += 1
    return {k: v for k, v in touched.items() if v}


def measure_patch_stats(patch_text: str, protected_prefixes: tuple[str, ...] = ()) -> PatchStats:
    """Measure files touched, added/deleted LOC, and whether protected test/config paths were modified."""
    files: list[str] = []
    added = 0
    deleted = 0
    for line in patch_text.splitlines():
        if line.startswith("diff --git "):
            parts = line.strip().split()
            if len(parts) >= 4 and parts[-1].startswith("b/"):
                fp = parts[-1][2:]
                if fp not in files:
                    files.append(fp)
        elif line.startswith("+") and not line.startswith("+++"):
            added += 1
        elif line.startswith("-") and not line.startswith("---"):
            deleted += 1

    touches_prot = any(
        any(fp == p or fp.startswith(p) or f"/{p}" in fp for p in protected_prefixes)
        for fp in files
    )
    return PatchStats(
        files_touched=len(files),
        added_lines=added,
        deleted_lines=deleted,
        total_loc=added + deleted,
        file_paths=files,
        touches_protected=touches_prot,
    )
