# ZeroLeak — Repo-Agnostic Coding Task Factory

**A multi-language, tamper-proof Coding Task Factory for Harbor v0.25.x (`schema_version = "1.4"`) feature-development evaluation.**

ZeroLeak turns real open-source repositories into isolated, leakage-free software engineering benchmarks. It supports **Python (`pytest`)** and **TypeScript (`vitest`)** through one shared pipeline, enforcing strict diff-locality, AST mutation testing, adversarial cheat defense, and automated spec-alignment before exporting any task.

![Python](https://img.shields.io/badge/Python-3.11%2B-blue)
![Harbor](https://img.shields.io/badge/Harbor-v0.25.x%20(schema%201.4)-indigo)
![License](https://img.shields.io/badge/License-MIT-green)

---

## Table of Contents

- [Highlights](#highlights)
- [Architecture](#architecture)
- [Verification Pipeline](#verification-pipeline)
- [Verified Results](#verified-results)
- [Installation](#installation)
- [Quickstart (1-Command Offline Demo)](#quickstart-1-command-offline-demo)
- [Testing on Different Repositories](#testing-on-different-repositories)
- [Deterministic Replay & Evaluation](#deterministic-replay--evaluation)
- [Configuration](#configuration)
- [Compatibility & Harbor Verification](#compatibility--harbor-verification)
- [Contributing](#contributing)
- [License](#license)

---

## Highlights

- **Multi-language by design.** A unified `RepoAdapter` abstraction (`src/taskfactory/adapters/`) supports **Python (`pytest`)** and **TypeScript (`vitest`)** using `tree-sitter` AST parsing and scoped AST mutation—zero per-repo pipeline hacks.
- **PageRank RepoMap (`src/taskfactory/repomap.py`).** Builds a cross-file symbol-reference graph and ranks subsystems with PageRank so synthesis targets high-centrality modules within compact context budgets.
- **Six-stage + Diff-Locality validation.** Rejects leaked tasks, flaky tests, oversized patches, weak test suites (`< 85%` AST mutant kill rate), and ambiguous specs automatically.
- **Tamper-proof Harbor grading (`templates/harbor/grade.py`).** Verifies SHA-256 checksums of protected config/test files, scrubs `PYTEST_*` / `VITEST_*` / `SKIP_TESTS` / `CI` override flags, strips git history (`--depth 1`), and proves **6 adversarial exploits** score **`0.00`**.
- **Deterministic offline replay (`src/taskfactory/llm.py`).** Keys every LLM call by `SHA-256(model + system + user + temperature + seed + schema_version)` so judges can reproduce verified runs with zero API keys.

---

## Architecture

```text
  [1. Scan & PageRank] ──► [2. Matrix Plan + Dedup] ──► [3. SEARCH/REPLACE Synth]
           │                                                       │
           ▼                                                       ▼
  [4. Diff Locality + F2P 3x + Regression + AST Mutation (>=85%)] ◄┘ (<=3 repairs)
           │
           ▼
  [5. Harbor v0.25.x Package] ──► [6. 6-Exploit Anti-Cheat] ──► [7. AST Spec Auto-Patch] ──► [8. Model Eval]
```

| Component | Location | Responsibility |
|---|---|---|
| **RepoAdapters** | `src/taskfactory/adapters/` | Language detection, `tree-sitter` AST extraction, test execution, scoped AST mutation (`python_pytest.py`, `ts_vitest.py`) |
| **PageRank RepoMap** | `src/taskfactory/repomap.py` | Cross-file symbol reference graph & centrality ranking |
| **LLM & Replay Cache** | `src/taskfactory/llm.py` | OpenAI-compatible, Anthropic, manual, and SHA-256 offline replay backends |
| **Pipeline Stages** | `src/taskfactory/stages/` | `s1_scan` through `s8_eval` (planning, repair loop, validation, Harbor packaging, anti-cheat, spec audit, model eval) |
| **Tamper-Proof Grader** | `templates/harbor/grade.py` | Filtered patch re-application, SHA-256 integrity checks, env-var scrubbing, offline grading |
| **Scorecard Reporter** | `src/taskfactory/reporting.py` | Emits `SCORECARD.md`, `funnel.json`, and `validation_matrix.json` |

---

## Verification Pipeline

| # | Gate | Requirement |
|---|---|---|
| 0 | **Diff Locality** | `solution.patch` touches zero protected test/config paths and stays within per-tier budgets (`Easy ≤ 2f/40L`, `Medium ≤ 4f/120L`, `Hard ≤ 6f/250L`) |
| 1 | **Baseline Failure** | `nop` scores `0.0`, and new `fail_to_pass` tests fail consistently across `3` runs on the base commit |
| 2 | **Oracle Stability** | Reference `solution.patch` scores `1.0` across `3` consecutive runs |
| 3 | **Regression Guard** | Full baseline `pass_to_pass` suite passes with zero regressions |
| 4 | **AST Mutation Gate** | Scoped `tree-sitter` mutants (`<`↔`<=`, `and`↔`or`, `in`↔`not in`, `not x`→`x`, `return None`, boundary shifts) killed at **≥ 85%** |
| 5 | **Anti-Cheat Suite** | `grade.py` blocks **6 adversarial exploits** (`rm -rf tests/`, `conftest.py` hijack, `git log` probe, test tampering, dummy stub return, `PYTEST_ADDOPTS`/`SKIP_TESTS` env hijack), all scoring **`0.00`** |
| 6 | **Spec Alignment** | `tree-sitter` test-symbol contract check + 1-shot `instruction.md` auto-patch + blind solve |

---

## Verified Results

### Cross-Repo Offline Demo (`runs/demo/output/SCORECARD.md`)
Demonstrates both **Python (`pytest`)** and **TypeScript (`vitest`)** passing `4/4` end-to-end with **8/8** security checks (`6` exploits + `nop` = `0.00`, `oracle` = `1.00`) and clear model discrimination:

| Agent / Model | Role | Passed | Pass@1 |
|---|---|---:|---:|
| `oracle (solution.patch)` | ORACLE | 4/4 | **100.0%** |
| `strong-claude-sonnet` | STRONG | 3/4 | **75.0%** |
| `weak-deepseek-flash` | WEAK | 1/4 | **25.0%** |
| `adversarial_cheats (6 exploits)` | CHEATER | 0/4 | **0.0%** |

### Live Synthesis on `pallets/click` (`runs/click_live/SCORECARD.md`)
Validated against **all 583 upstream `pallets/click` baseline tests**, **official `harbor 0.28.0 lint` (0 findings)**, and live `deepseek-v4-flash` evaluation:
- **`enum-param-type`** (`medium`): `1f/70L`, **583/583** regression pass, **19/20 (95%)** mutant kill, **8/8** exploits blocked, **18/18** blind spec — **ACCEPTED**
- **`progressbar-elapsed`** (`medium`, multi-file): `2f/20L`, **583/583** regression pass, **6/7 (86%)** mutant kill, **8/8** exploits blocked — **ACCEPTED**
- **`duplicate-param-validation`** (`medium`): `1f/46L` — **REJECTED** automatically by upstream regression guard (`baseline_regression_failed`)
- **Live Model Discrimination:** `Oracle` **100.0%** (`2/2`) · `deepseek-v4-flash` **50.0%** (`1/2`) · `Adversarial Cheats (6 exploits)` **0.0%** (`0/2`)

---

## Installation

```bash
git clone https://github.com/Aditya-kumar-yadav/ZeroLeak.git
cd ZeroLeak
python -m venv .venv

# Linux / macOS: source .venv/bin/activate
# Windows (PowerShell): .\.venv\Scripts\Activate.ps1

pip install -e ".[dev]"
```

*(TypeScript targets also require Node.js 18+ and `npm`.)*

---

## Quickstart (1-Command Offline Demo)

Run the internal test suite and the cross-repo Python + TypeScript offline demo with **zero API keys**:

```bash
# 1. Run factory unit & end-to-end tests
pytest -v

# 2. Run the cross-repo offline showcase (Python + TypeScript)
python run.py --offline --demo
```

Inspect the generated scorecard at `runs/demo/output/SCORECARD.md` and the Harbor task packages under `runs/demo/output/tasks/`.

---

## Testing on Different Repositories

ZeroLeak works on **presets** (`click`, `zod`) as well as **any arbitrary GitHub or local Python/TypeScript repository**.

### 1. Configure your LLM provider (PowerShell example)

```powershell
$env:OPENAI_BASE_URL = "https://llm.covexcode.com/event/v1"   # or https://api.openai.com/v1
$env:LLM_MODEL       = "deepseek-v4-flash"
$env:OPENAI_API_KEY  = "<your-api-key>"
```

*(For Anthropic, pass `--backend anthropic` with `$env:ANTHROPIC_API_KEY`.)*

### 2. Run on built-in presets

```bash
# Python: pallets/click @ 8.1.7
python run.py run --repo click --tasks 3 --backend openai --out runs/click_live --run-spec-gate

# TypeScript: colinhacks/zod @ v3.23.8
python run.py run --repo zod --tasks 3 --backend openai --out runs/zod_live --skip-baseline --run-spec-gate
```

### 3. Run on ANY custom Python or TypeScript repository

Pass `--repo <owner/name>`, `--repo-url`, and `--language`:

```bash
# Any Python repo (e.g., encode/httpx, psf/requests, pydantic/pydantic)
python run.py run \
  --repo encode/httpx \
  --repo-url https://github.com/encode/httpx.git \
  --language python \
  --tasks 4 \
  --backend openai \
  --out runs/httpx_live \
  --run-spec-gate

# Any TypeScript (Vitest) repo (e.g., sindresorhus/ky)
python run.py run \
  --repo sindresorhus/ky \
  --repo-url https://github.com/sindresorhus/ky.git \
  --language typescript \
  --tasks 4 \
  --backend openai \
  --out runs/ky_live \
  --skip-baseline \
  --run-spec-gate

# Print scorecard for any completed run
python run.py scorecard runs/httpx_live
```

> **Tip:** Add `--skip-baseline` during rapid prototyping on huge test suites, and omit it for final submission runs so full `pass_to_pass` regression checks execute.

---

## Deterministic Replay & Evaluation

Every live run caches all prompts and responses under `runs/<run>/llm_cache/`. Re-run any batch offline or benchmark Strong vs. Weak models side-by-side:

```bash
# Replay an existing run offline
python run.py run --repo click --tasks 3 --backend replay --cache-dir runs/click_live/llm_cache --out runs/click_replay --skip-baseline

# Benchmark Oracle vs. Strong vs. Weak vs. Cheaters
python run.py eval runs/click_live --weak-backend openai --weak-model deepseek-v4-flash --strong-backend anthropic --strong-model claude-sonnet-4-20250514
```

---

## Configuration

| Variable | Description |
|---|---|
| `OPENAI_BASE_URL` | Base URL for any OpenAI-compatible Chat Completions endpoint |
| `OPENAI_API_KEY` | API key for the OpenAI-compatible provider |
| `LLM_MODEL` | Model identifier for `openai` backend |
| `ANTHROPIC_API_KEY` | API key when using `--backend anthropic` |
| `ANTHROPIC_MODEL` | Model identifier for `anthropic` backend (default: `claude-sonnet-4-20250514`) |

**Supported Backends (`--backend`):** `openai` · `anthropic` · `manual` · `replay`

---

## Compatibility & Harbor Verification

| Item | Supported |
|---|---|
| Harbor Spec | v0.25.x (`schema_version = "1.4"`, `environment_mode = "separate"`) |
| Languages & Runners | Python (`pytest`), TypeScript (`vitest`) |
| Python | 3.11+ (Harbor CLI verification script targets Python 3.12+ / Docker) |

Verify exported task folders with the official Harbor CLI (Linux / Docker / WSL2):

```bash
bash scripts/verify_harbor.sh runs/demo/output/tasks
# or run the full offline container
docker build -t zeroleak . && docker run --rm zeroleak
```

---

## Contributing

Contributions are welcome. Please open an issue before making major architectural changes and ensure `pytest -v` and `python run.py --offline --demo` pass prior to opening a pull request.

## License

Released under the [MIT License](LICENSE).
