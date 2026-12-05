# TaskFactory — Repo-Agnostic Coding Task Factory

An automated, multi-language **Coding Task Factory** built for **Harbor v0.25.x** (`schema_version = "1.4"`) feature-development evaluation.

## Architecture

- **Multi-Language `RepoAdapter` (`src/taskfactory/adapters/`):** One uniform factory pipeline supporting **Python (`pytest`)** and **TypeScript (`vitest`)** via `tree-sitter` AST parsing and scoped AST mutation.
- **Deterministic SHA-256 LLM Replay Cache (`src/taskfactory/llm.py`):** Supports `openai` (any OpenAI-compatible endpoint via `OPENAI_BASE_URL`), `anthropic`, `manual`, and offline `replay` modes.
- **6-Gate Verification Pipeline:**
  1. `nop = 0.0` & 3× `fail_to_pass` stability on pinned base commit
  2. `oracle = 1.0` & 3× stability on reference patch
  3. Full baseline `pass_to_pass` regression guard
  4. Scoped `tree-sitter` AST mutation testing (`>= 85%` kill rate)
  5. Tamper-proof Harbor `tests/grade.py` + 3 adversarial cheat-agent checks (all score `0.0`)
  6. Blind cross-model spec-alignment gate (`instruction.md` traceability + blind solve)

## Quickstart

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"

# Verify factory internals + end-to-end 6-gate pipeline
pytest -v
```

### Live Generation (OpenAI-compatible / Covexcode or Anthropic)

```powershell
# Example (PowerShell)
$env:OPENAI_BASE_URL="https://llm.covexcode.com/event/v1"
$env:LLM_MODEL="deepseek-v4-flash"
$env:OPENAI_API_KEY="your-key"

taskfactory run --repo click --tasks 5 --backend openai --out runs/click_live
taskfactory run --repo zod  --tasks 5 --backend openai --out runs/zod_live --skip-baseline
taskfactory scorecard runs/click_live
```

Every live run populates `runs/<run>/llm_cache/`, which can be replayed deterministically offline with `--backend replay`.
